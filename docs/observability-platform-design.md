# Agent Observability Platform — 完整设计文档

**Author**: System Architect  
**Date**: 2026-05-31  
**Status**: Design Phase  
**Version**: v1.0

---

## 目录

1. [Current Architecture Analysis](#1-current-architecture-analysis)
2. [Trace Architecture Design](#2-trace-architecture-design)
3. [Span Model Design](#3-span-model-design)
4. [Storage Design](#4-storage-design)
5. [Metrics Design](#5-metrics-design)
6. [Timeline Design](#6-timeline-design)
7. [DAG Design](#7-dag-design)
8. [Required Code Changes](#8-required-code-changes)
9. [File Structure Changes](#9-file-structure-changes)

---

## 1. Current Architecture Analysis

### 1.1 AgentHook 生命周期（完整剖析）

`AgentHook`（`nanobot/agent/hook.py`）是 AgentRunner 暴露的**唯一扩展面**，定义了如下生命周期回调：

```
┌──────────────────────────────────────────────────────────────────────┐
│                        AgentRunner.run()                             │
│                                                                      │
│  for iteration in range(max_iterations):                             │
│    ┌──────────────────────┐                                          │
│    │ 1. context=messages  │ context = AgentHookContext(              │
│    │    governance        │   iteration, messages)                   │
│    └──────────┬───────────┘                                          │
│               │                                                      │
│               ▼                                                      │
│    ┌──────────────────────┐  hook.before_iteration(context)          │
│    │ 2. LLM call          │  ▶ 模型调用前，消息列表已完成修复/压缩   │
│    └──────────┬───────────┘  ◀ context 含 iteration + messages       │
│               │                                                      │
│               ▼                                                      │
│    ┌──────────────────────┐  hook.on_stream(context, delta)          │
│    │ 3. streaming         │  ▶ 每次 content delta 到达时             │
│    │    (if streaming)    │  hook.on_stream_end(context, resuming)   │
│    └──────────┬───────────┘  ▶ streaming 结束时                      │
│               │                                                      │
│               ▼                                                      │
│    ┌──────────────────────┐  context.response = response             │
│    │ 4. response 赋值     │  context.usage = {prompt, completion}    │
│    │    to context        │  context.tool_calls = [...]              │
│    └──────────┬───────────┘                                          │
│               │                                                      │
│         (if tool_calls)    hook.before_execute_tools(context)        │
│               │            ▶ 工具执行前的最后 hook                   │
│               ▼                                                      │
│    ┌──────────────────────┐  _execute_tools() → results, events      │
│    │ 5. tool execution    │  context.tool_results = results          │
│    └──────────┬───────────┘  context.tool_events = events            │
│               │                                                      │
│         (if no tool_calls) hook.finalize_content(context, content)   │
│               │                                                     │
│               ▼                                                      │
│    ┌──────────────────────┐  hook.after_iteration(context)           │
│    │ 6. iteration 结束    │  ▶ 每次迭代结束，无论成功/失败/tool      │
│    └──────────────────────┘  ◀ context 完整（含 error/stop_reason）  │
│                                                                      │
│  hook.finalize_content 还可能被 finalization_retry 路径调用           │
└──────────────────────────────────────────────────────────────────────┘
```

**AgentHookContext 字段（完整数据面）**：

| 字段 | 类型 | 含义 | 赋值时机 |
|------|------|------|----------|
| `iteration` | `int` | 当前第几次 LLM 调用 | 构造函数 |
| `messages` | `list[dict]` | **可变**消息列表引用（governance 后） | 构造函数 |
| `response` | `LLMResponse` | 模型原始响应 | 步骤 4 |
| `usage` | `dict` | `{prompt_tokens, completion_tokens}` | 步骤 4 |
| `tool_calls` | `list[ToolCallRequest]` | 本轮工具调用 | 步骤 4 |
| `tool_results` | `list[Any]` | 工具执行结果 | 步骤 5 |
| `tool_events` | `list[dict]` | `[{status:"ok"/"error","detail":...}]` | 步骤 5 |
| `streamed_content` | `bool` | 是否经历了流式输出 | 步骤 3 |
| `streamed_reasoning` | `bool` | 是否经历了 reasoning 流式 | 步骤 3-4 间 |
| `final_content` | `str` | 最终输出文本 | 步骤 6 前 |
| `stop_reason` | `str` | 停止原因 | 步骤 6 前 |
| `error` | `str` | 错误信息 | 步骤 6 前 |

**关键观察**：

1. **Hook 是 runner 的唯一出口**。AgentLoop 通过 `AgentProgressHook`（子类）消费 runner 事件，再通过 `CompositeHook` 组合用户自定义 hook。
2. **context.messages 是可变引用**——`after_iteration` 时的消息状态就是最新状态。
3. **每个 iteration 保证触发 `after_iteration`**，即使在 error/continue 路径。

### 1.2 CompositeHook 扩展机制

```python
# nanobot/agent/hook.py:70-122
class CompositeHook(AgentHook):
    def __init__(self, hooks: list[AgentHook]):
        self._hooks = list(hooks)

    # 生命周期回调按顺序 Fan-out：
    #   before_iteration   → 所有 hook 依次调用（安全无异常）
    #   on_stream          → 所有 hook 依次调用
    #   before_execute_tools → 所有 hook 依次调用
    #   after_iteration    → 所有 hook 依次调用
    #   finalize_content   → Pipeline 模式（上一个输出是下一个输入）

    # 隔离策略：
    #   - 非 reraise hook 的异常被吞掉并记录日志
    #   - reraise=True 的 hook 异常会传播
```

**实际装配链**（`AgentLoop._run_agent_loop` L689-691）：

```python
loop_hook = AgentProgressHook(...)       # 核心：progress → channel
hook = CompositeHook([loop_hook] + self._extra_hooks)  # extra_hooks 来自构造参数
```

**关键结论**：任何新 hook 都可以通过 `extra_hooks` 参数注入，无需修改 loop/runner 代码。这是 tracing hook 的**零侵入接入点**。

### 1.3 tool_events 数据结构

`progress_events.py` 定义了完整的工具事件 schema：

```python
# Start 事件
{"version": 1, "phase": "start", "call_id": str,
 "name": str, "arguments": dict, "result": None, "error": None,
 "files": [], "embeds": []}

# End 事件（成功）
{"version": 1, "phase": "end", "call_id": str,
 "name": str, "arguments": dict, "result": Any,
 "error": None, "files": [...], "embeds": [...]}

# End 事件（失败）
{"version": 1, "phase": "error", "call_id": str,
 "name": str, "arguments": dict, "result": None,
 "error": str, "files": [], "embeds": []}
```

**WebUI 已消费此格式**（`webui/src/lib/tool-traces.ts`）做合并和去重，意味着 tracing 层可以直接复用此格式而不破坏前端兼容性。

### 1.4 Turn 状态机（AgentLoop._process_message）

```
         ┌──────────┐
         │ RESTORE  │  恢复 checkpoint、session、file_states
         └────┬─────┘
              │ "ok"
         ┌────▼─────┐
         │ COMPACT  │  TTL 检查、Dream 调度、token consolidation
         └────┬─────┘
              │ "ok"
         ┌────▼─────┐
         │ COMMAND  │  命令路由检查（/help, /stop, /model 等）
         └───┬──┬───┘
     "dispatch" │ "shortcut"
         ┌────▼──┐  ┌────▼──┐
         │ BUILD │  │  DONE  │  （命令直接处理，无 LLM 调用）
         └───┬───┘  └───────┘
             │ "ok"
         ┌───▼───┐
         │  RUN  │  实际 LLM 交互（_run_agent_loop → runner.run()）
         └───┬───┘
             │ "ok"
         ┌───▼───┐
         │ SAVE  │  保存 turn 结果到 session history
         └───┬───┘
             │ "ok"
         ┌───▼───┐
         │RESPOND│  组装 OutboundMessage → bus
         └───┬───┘
             │ "ok"
         ┌───▼───┐
         │ DONE  │
         └───────┘
```

**已有 tracing 基础设施**：`TurnContext.trace: list[StateTraceEntry]` 已记录每个状态的耗时。`StateTraceEntry` 含 `state, started_at, duration_ms, event, error`。

### 1.5 Memory 调用流程

**Consolidator**（token 触发式）：
```
AgentLoop._process_system_message
  → consolidator.maybe_consolidate_by_tokens(session)
    → estimate_session_prompt_tokens(session)          # 纯 LLM 调用估算
    → pick_consolidation_boundary(session, tokens_to_remove)
    → archive(chunk)                                    # LLM 调用做摘要
    → 写入 history.jsonl
```

**Dream**（定时 cron，两阶段）：
```
Dream.run()
  → read_unprocessed_history(since_cursor)              # 纯 I/O
  → Phase 1: provider.chat_with_retry(...)              # 纯 LLM 分析
  → Phase 2: AgentRunner.run(spec)                      # 完整 agent run（只读/写文件）
    → 用自己的 minimal ToolRegistry (read_file, edit_file, write_file)
  → 更新 .dream_cursor
```

**关键点**：Dream phase 2 内部运行了一个完整的 `AgentRunner` 循环——它**也应该被 trace**。

### 1.6 Subagent / Spawn 流程

```
SpawnTool.execute(task)
  → SubagentManager.run(task_id, task, ...)
    → asyncio.create_task(_run_subagent(...))
      → AgentRunner.run(spec)                           # 独立完整的 agent run
        → hook = _SubagentHook(task_id, status)          # 自己实现 AgentHook
          → after_iteration: 更新 status.tool_events, usage, error
          → before_execute_tools: 日志记录
```

**关键点**：subagent 是独立的 runner 实例，有自己的 hook。要追踪它们需要 hook 能够感知父子关系。

---

## 2. Trace Architecture Design

### 2.1 设计原则

1. **OpenTelemetry 语义对齐**：Span 命名、属性 key、状态码遵循 OTel conventions，确保未来可导出到 Jaeger/Tempo/Phoenix。
2. **Hook 优先，零侵入**：所有 trace 数据收集通过 `AgentHook` 子类完成，绝不修改 runner/loop/provider。
3. **先写后读**：存储层用 append-only JSONL，与 nanobot 现有 `history.jsonl` 模式一致。
4. **低开销**：trace 收集在 `after_iteration` 中同步写入（async I/O 但无额外 LLM 调用），不增加延迟。

### 2.2 整体架构

```
┌──────────────────────────────────────────────────────────────────────┐
│                        AgentLoop                                     │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │                    AgentRunner.run()                           │  │
│  │  iteration-0: LLM → Tool(exec) → Tool(read)                   │  │
│  │  iteration-1: LLM → final response                            │  │
│  │                          │                                     │  │
│  │                          ▼ CompositeHook                       │  │
│  │  ┌───────────┬───────────────────┬──────────────────────┐     │  │
│  │  │ProgressHook│  TraceHook (NEW) │ ...user hooks         │     │  │
│  │  └───────────┴───────┬───────────┴──────────────────────┘     │  │
│  └──────────────────────┼────────────────────────────────────────┘  │
│                         │                                            │
│  ┌──────────────────────┼────────────────────────────────────────┐  │
│  │              TraceCollector                                    │  │
│  │                                                                │  │
│  │  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────┐  │  │
│  │  │ SpanBuilder  │  │ TraceStore   │  │ MetricsAggregator    │  │  │
│  │  │ (context→    │  │ (JSONL/SQL)  │  │ (in-memory counters) │  │  │
│  │  │  span tree)  │  │              │  │                      │  │  │
│  │  └─────────────┘  └──────┬───────┘  └──────────────────────┘  │  │
│  │                          │                                      │  │
│  └──────────────────────────┼─────────────────────────────────────┘  │
│                             │                                        │
│  ┌──────────────────────────┼─────────────────────────────────────┐  │
│  │                  Export Layers                                  │  │
│  │  ┌──────────┐  ┌─────────────┐  ┌──────────────────┐          │  │
│  │  │ JSONL    │  │ OTLP/gRPC   │  │ Langfuse Compat  │          │  │
│  │  │ (local)  │  │ (Jaeger等)  │  │ (HTTP export)    │          │  │
│  │  └──────────┘  └─────────────┘  └──────────────────┘          │  │
│  └────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

### 2.3 Trace 层级定义

```
Trace ─── 一次用户消息的完整处理（从接收到响应发出）
  │
  ├─ Span: "turn"              — 整个 turn 处理
  │   ├─ Span: "state.restore"  — 状态恢复
  │   ├─ Span: "state.compact"  — 压缩检查
  │   ├─ Span: "state.command"  — 命令路由
  │   ├─ Span: "state.build"    — 上下文构建
  │   ├─ Span: "state.run"      — LLM runner 循环
  │   │   ├─ Span: "iteration.0"
  │   │   │   ├─ Span: "llm.call"        — 模型调用
  │   │   │   ├─ Span: "tool.exec"       — 工具: exec
  │   │   │   └─ Span: "tool.read"       — 工具: read_file
  │   │   └─ Span: "iteration.1"
  │   │       └─ Span: "llm.call"
  │   ├─ Span: "state.save"    — 结果保存
  │   └─ Span: "state.respond" — 响应发送
  │
  ├─ Span: "memory.consolidate"  — token 触发式 consolidation
  │   └─ Span: "llm.call"
  │
  └─ Span: "memory.dream"        — 定时 Dream 处理
      ├─ Span: "llm.call"        — Phase 1
      └─ Span: "agent.run"       — Phase 2 (完整 runner)
          └─ Span: "iteration.*"
```

---

## 3. Span Model Design

### 3.1 核心 Span 数据模型

```python
@dataclass
class Span:
    # ---- Identity ----
    span_id: str              # 16-char hex (otlp-compatible)
    trace_id: str             # 32-char hex, 一次用户消息对应一个 trace_id
    parent_span_id: str | None

    # ---- Semantic ----
    name: str                 # e.g. "llm.call", "tool.exec", "turn"
    kind: SpanKind            # CLIENT | SERVER | INTERNAL | PRODUCER | CONSUMER
    status: SpanStatus        # OK | ERROR

    # ---- Timing ----
    start_time_ns: int        # time.monotonic_ns()
    end_time_ns: int          # filled on span finish

    # ---- Context ----
    session_key: str          # 哪个会话
    channel: str              # 哪个渠道 (telegram/slack/websocket...)
    turn_id: str              # 哪个 turn（可关联到 TurnContext.turn_id）

    # ---- Attributes (type-specific) ----
    attributes: dict[str, Any]  # 见下文各 Span 类型的属性定义

    # ---- Events (time-ordered) ----
    events: list[SpanEvent]   # 关键时间点

    # ---- Links (causal) ----
    links: list[SpanLink]     # 关联其他 span（如 subagent → 父 agent）
```

### 3.2 各 Span 类型属性定义

#### 3.2.1 `llm.call`

| Attribute | 类型 | 说明 |
|-----------|------|------|
| `llm.provider` | `str` | 提供商名称 (anthropic/openai/bedrock) |
| `llm.model` | `str` | 模型名称 |
| `llm.temperature` | `float` | 采样温度 |
| `llm.max_tokens` | `int` | 最大输出 token |
| `llm.reasoning_effort` | `str` | reasoning 等级 |
| `llm.request.messages_count` | `int` | 发送消息数 |
| `llm.request.tool_count` | `int` | 可用工具数 |
| `llm.request.estimated_prompt_tokens` | `int` | 估算输入 token |
| `llm.usage.prompt_tokens` | `int` | 实际输入 token |
| `llm.usage.completion_tokens` | `int` | 实际输出 token |
| `llm.usage.total_tokens` | `int` | 总 token |
| `llm.response.finish_reason` | `str` | stop / length / tool_calls / error |
| `llm.response.tool_calls_count` | `int` | 返回的 tool call 数量 |
| `llm.response.content_length` | `int` | 输出文本长度 |
| `llm.streaming` | `bool` | 是否流式 |
| `llm.retry_count` | `int` | 重试次数（如有） |
| `llm.cost_usd` | `float` | 估算费用 |

#### 3.2.2 `tool.exec`

| Attribute | 类型 | 说明 |
|-----------|------|------|
| `tool.name` | `str` | exec / read_file / spawn / web_search ... |
| `tool.call_id` | `str` | 工具调用的唯一 ID |
| `tool.arguments` | `dict` | 调用参数（sanitized，截断大值） |
| `tool.arguments_length` | `int` | 原始参数字符数 |
| `tool.status` | `str` | ok / error |
| `tool.result_length` | `int` | 结果字符数 |
| `tool.result_preview` | `str` | 结果前 200 字符 |
| `tool.error` | `str` | 错误信息 |
| `tool.duration_ms` | `int` | 执行耗时 |
| `tool.category` | `str` | filesystem / shell / web / mcp / memory / agent |

#### 3.2.3 `turn` / `state.*`

`turn` span 作为根 span：

| Attribute | 类型 | 说明 |
|-----------|------|------|
| `turn.state_count` | `int` | 经过的状态数 |
| `turn.state_path` | `str` | 状态路径（如 RESTORE→COMPACT→BUILD→RUN→SAVE→RESPOND） |
| `turn.iterations` | `int` | LLM 迭代次数 |
| `turn.tools_used` | `list[str]` | 使用的工具名列表 |
| `turn.tools_count` | `int` | 工具调用总数 |
| `turn.stop_reason` | `str` | completed / max_iterations / error |
| `turn.had_injections` | `bool` | 是否有中途注入 |
| `turn.had_subagents` | `bool` | 是否触发了 subagent |
| `turn.user_message_preview` | `str` | 用户消息前 100 字符 |

`state.*` span（如 state.run, state.compact）：

| Attribute | 类型 | 说明 |
|-----------|------|------|
| `state.name` | `str` | RESTORE / COMPACT / BUILD / RUN / SAVE / RESPOND |
| `state.event` | `str` | 状态转换事件 (ok / dispatch / shortcut) |

#### 3.2.4 `memory.consolidate` / `memory.dream`

| Attribute | 类型 | 说明 |
|-----------|------|------|
| `memory.operation` | `str` | consolidate / dream |
| `memory.entries_processed` | `int` | 处理的 history 条目数 |
| `memory.batch_size` | `int` | dream 的批次大小 |
| `memory.messages_archived` | `int` | consolidate 归档的消息数 |
| `memory.summary_length` | `int` | 生成的摘要长度 |

### 3.3 SpanEvent 模型

用于记录 span 内的关键时间点（如第一个 token 到达时间）：

```python
@dataclass
class SpanEvent:
    name: str                 # "first_token", "tool_start", "tool_end"
    timestamp_ns: int         # 事件发生时间
    attributes: dict[str, Any]
```

### 3.4 SpanLink 模型

用于跨 trace 关联（如 subagent trace → 父 agent trace）：

```python
@dataclass
class SpanLink:
    trace_id: str
    span_id: str
    attributes: dict[str, Any]  # {"relationship": "subagent", "task_id": "..."}
```

---

## 4. Storage Design

### 4.1 存储后端分层

```
TraceStore (抽象接口)
  ├── JsonlTraceStore   — 本地 JSONL 文件（默认，零依赖）
  ├── SqliteTraceStore  — 本地 SQLite（支持查询）
  └── OtlpExporter      — 远程后端（Jaeger/Tempo/Phoenix/Langfuse）
```

### 4.2 JSONL 存储格式（默认）

**存储路径**：`<workspace>/traces/`

```
traces/
├── traces.jsonl        # 完整 trace 数据，每条一行 JSON
├── metrics.jsonl       # 聚合指标快照
└── .cursor             # 自增 ID
```

**traces.jsonl 单行结构**（每个 span 完成时写入一行）：

```json
{
  "trace_id": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6",
  "span_id": "1a2b3c4d5e6f7a8b",
  "parent_span_id": "feedfacecafebeef",
  "name": "llm.call",
  "kind": "CLIENT",
  "start_time_ns": 1717000000000000000,
  "end_time_ns": 1717000001500000000,
  "duration_ms": 1500,
  "session_key": "telegram:12345",
  "channel": "telegram",
  "turn_id": "telegram:12345:1717000000000000000",
  "status": "OK",
  "attributes": {
    "llm.provider": "anthropic",
    "llm.model": "claude-sonnet-4-6",
    "llm.usage.prompt_tokens": 1200,
    "llm.usage.completion_tokens": 300,
    "llm.cost_usd": 0.015
  },
  "events": [
    {"name": "first_token", "timestamp_ns": 1717000001000000000}
  ],
  "links": []
}
```

### 4.3 SQLite 查询 Schema（可选增强）

```sql
CREATE TABLE traces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL,
    span_id TEXT UNIQUE NOT NULL,
    parent_span_id TEXT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    session_key TEXT NOT NULL,
    channel TEXT NOT NULL,
    start_time_ns INTEGER NOT NULL,
    end_time_ns INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    attributes TEXT NOT NULL DEFAULT '{}',  -- JSON blob
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_traces_trace_id ON traces(trace_id);
CREATE INDEX idx_traces_name ON traces(name);
CREATE INDEX idx_traces_session ON traces(session_key);
CREATE INDEX idx_traces_start ON traces(start_time_ns);
CREATE INDEX idx_traces_channel ON traces(channel);
```

### 4.4 保留策略

| 策略 | 默认值 | 说明 |
|------|--------|------|
| `max_file_size_mb` | 100 | JSONL 文件上限，超过后 rotate |
| `max_entries` | 100000 | 超过后压缩（只保留最近 N 条） |
| `retention_days` | 30 | 超过此天数自动清理 |

---

## 5. Metrics Design

### 5.1 指标分类

#### Session 级指标（即时计算）

```
session:
  total_turns: int
  total_iterations: int
  total_tool_calls: int
  total_llm_calls: int
  total_prompt_tokens: int
  total_completion_tokens: int
  total_cost_usd: float
  avg_turn_latency_ms: float
  p95_turn_latency_ms: float        # 需要存储所有 latency 做分位
  error_rate: float
  tool_success_rate: float
  memory_consolidations: int
  injections_count: int
  subagents_spawned: int
```

#### Tool 级指标（按 tool name 聚合）

```
tool:
  tool.name: str
  call_count: int
  success_count: int
  error_count: int
  avg_duration_ms: float
  p50_duration_ms: float
  p95_duration_ms: float
  total_input_chars: int
  total_output_chars: int
```

#### Provider 级指标

```
provider:
  provider.name: str
  model.name: str
  call_count: int
  error_count: int
  avg_latency_ms: float
  total_prompt_tokens: int
  total_completion_tokens: int
  total_cost_usd: float
  avg_tokens_per_second: float
```

### 5.2 指标聚合策略

- **实时聚合**：`MetricsAccumulator` 在 `after_iteration` 中更新内存计数器（O(1) 开销）
- **定期落盘**：每 30 秒或每 100 个 span 触发一次 `metrics.jsonl` 写入
- **不引入外部时序数据库**（轻量化优先）

---

## 6. Timeline Design

### 6.1 Timeline 视图目标

提供一个时间线视图，展示一次 turn 的完整执行瀑布图：

```
Turn Timeline (trace_id: abc123)
═══════════════════════════════════════════════════════════════════
 0ms                                                12000ms

 [state.restore ▏2ms]
 [state.compact ▏5ms]
 [state.command ▏1ms]
 [state.build   ▏8ms]
 [state.run ──────────────────────────────────────▏11800ms]
   ├─ [iteration.0 ──────────────────────────────▏6000ms]
   │    ├─ [llm.call ────────────▏3500ms]
   │    │    └─ first_token @ 800ms
   │    ├─ [tool.exec ───▏1200ms]
   │    └─ [tool.read  ▏80ms]
   └─ [iteration.1 ─────────────────────▏5800ms]
        ├─ [llm.call ────────────▏3500ms]
        └─ final_response @ 5700ms
 [state.save    ▏3ms]
 [state.respond ▏2ms]
═══════════════════════════════════════════════════════════════════
 Total: 12016ms | LLM: 7000ms | Tools: 1280ms | Overhead: 3736ms
 Tokens: 12,400 in / 2,800 out | Cost: $0.162
```

### 6.2 渲染数据格式

API 返回的 timeline 数据结构：

```json
{
  "trace_id": "abc123",
  "total_duration_ms": 12016,
  "breakdown": {
    "llm_time_ms": 7000,
    "tool_time_ms": 1280,
    "overhead_ms": 3736
  },
  "spans": [
    {
      "span_id": "001",
      "name": "llm.call",
      "depth": 2,
      "start_offset_ms": 0,
      "duration_ms": 3500,
      "attributes": {
        "model": "claude-sonnet-4-6",
        "tokens_in": 8000,
        "tokens_out": 1500
      },
      "events": [
        {"name": "first_token", "offset_ms": 800}
      ]
    }
  ]
}
```

---

## 7. DAG Design

### 7.1 Span 父子关系 DAG

在一次 turn 中，span 之间不总是严格的树状关系。以下是 DAG 边：

```
┌──────────────────┐
│  turn (root)     │
└────────┬─────────┘
         │
    ┌────┴──────────────────────────┐
    │                               │
    ▼                               ▼
┌────────────┐              ┌────────────────┐
│ state.restore│             │ state.compact   │
└────────────┘              └────────────────┘
    (sequential, 通过 parent=root 连接)

┌────────────┐
│ state.run  │  ←── parent=root
└─────┬──────┘
      │
 ┌────┴──────────────────────────┐
 │                               │
 ▼                               ▼
┌────────────┐              ┌────────────┐
│ iteration.0│              │ iteration.1│
└─────┬──────┘              └─────┬──────┘
      │                           │
 ┌────┼────┐                 ┌───┴───┐
 │    │    │                 │       │
 ▼    ▼    ▼                 ▼       ▼
[llm] [tool] [tool]        [llm]  [final]
 .call .exec  .read         .call  (text)

Concurrent tools (iteration.0):
  llm.call → tool.exec (by_tool)
  llm.call → tool.read (by_tool)
  不推荐 tool 之间加 link（它们由 LLM 返回顺序决定）
```

### 7.2 跨 Trace DAG（Subagent）

```
Trace A (父):                    Trace B (子 subagent):
┌──────────┐                     ┌──────────┐
│ turn     │                     │ turn     │
│  ├─ llm  │                     │  ├─ llm  │
│  ├─ tool │── SpanLink ────────▶│  ├─ tool │
│  │ .spawn│  (trace_id=B,       │  └─ ...  │
│  └─ llm  │   span_id=root_B,   └──────────┘
└──────────┘   rel="spawned_by")
```

### 7.3 跨 Trace DAG（Memory Consolidation / Dream）

```
Trace A (用户 turn):
┌──────────┐
│ turn     │── SpanLink ────────┐
│  ├─ ...  │  (rel="triggers")  │
│  └─ save │                    │
└──────────┘                    │
                     ┌──────────▼──────────┐
                     │ Trace B (memory)    │
                     │ ├─ consolidate      │
                     │ │   └─ llm.call     │
                     │ └─ dream            │
                     │     ├─ llm.call     │
                     │     └─ agent.run    │
                     └─────────────────────┘
```

---

## 8. Required Code Changes

### 8.1 零修改区域（绝对不改）

- `nanobot/agent/runner.py` — 不改
- `nanobot/agent/loop.py` — 不改（除了 hook 注入点，但已有 `extra_hooks` 参数）
- `nanobot/providers/*` — 不改
- `nanobot/channels/*` — 不改
- `nanobot/agent/tools/*` — 不改
- `webui/*` — 第一阶段不改

### 8.2 新增文件

| 文件 | 行数估计 | 说明 |
|------|----------|------|
| `nanobot/tracing/__init__.py` | ~20 | 模块初始化，公开 exports |
| `nanobot/tracing/models.py` | ~120 | Span, SpanKind, SpanStatus, SpanEvent, SpanLink 数据类 |
| `nanobot/tracing/trace_hook.py` | ~180 | TraceHook(AgentHook) 实现 |
| `nanobot/tracing/collector.py` | ~100 | TraceCollector：span 管理、上下文传播 |
| `nanobot/tracing/store.py` | ~250 | JsonlTraceStore + SqliteTraceStore |
| `nanobot/tracing/metrics.py` | ~150 | MetricsAccumulator 实时聚合 |
| `nanobot/tracing/exporter.py` | ~100 | OtlpExporter（可选） |
| `nanobot/tracing/context.py` | ~60 | trace context 管理（contextvars 传播父 trace_id） |
| `tests/tracing/test_trace_hook.py` | ~200 | TraceHook 单元测试 |
| `tests/tracing/test_store.py` | ~100 | 存储层测试 |
| `tests/tracing/test_metrics.py` | ~80 | 指标测试 |

**总计**：~1360 行新 Python + ~380 行测试

### 8.3 修改文件（极小改动）

| 文件 | 改动量 | 说明 |
|------|--------|------|
| `nanobot/agent/loop.py` | +3 行 | 在 `__init__` 中实例化 TraceHook 并加入 `_extra_hooks`（当 tracing 启用时） |
| `nanobot/agent/subagent.py` | +5 行 | `_SubagentHook` 中注入父 trace_id 到 context |

**Loop 改动（示意）**：

```python
# 在 __init__ 末尾
self._extra_hooks: list[AgentHook] = hooks or []
if tracing_enabled:                              # +1
    from nanobot.tracing.trace_hook import TraceHook  # +1
    self._extra_hooks.append(TraceHook(...))          # +1
```

### 8.4 配置改动

在 `nanobot/config/schema.py` 中 `ToolsConfig` 或新增 `ObservabilityConfig`：

```python
class ObservabilityConfig(BaseModel):
    enabled: bool = False
    backend: Literal["jsonl", "sqlite"] = "jsonl"
    workspace_path: str | None = None  # 默认 {workspace}/traces/
    otlp_endpoint: str | None = None   # 如 "http://jaeger:4317"
    sample_rate: float = 1.0           # 1.0 = 全量, 0.1 = 10%
```

---

## 9. File Structure Changes

### 变更前

```
nanobot/
├── agent/
│   ├── hook.py
│   ├── loop.py
│   ├── memory.py
│   ├── runner.py
│   ├── subagent.py
│   └── tools/
├── providers/
├── channels/
├── session/
├── config/
├── utils/
│   └── progress_events.py
└── tracing/         ← 不存在
```

### 变更后

```
nanobot/
├── agent/
│   ├── hook.py          (不变)
│   ├── loop.py          (+3 行)
│   ├── memory.py        (不变)
│   ├── runner.py        (不变)
│   ├── subagent.py      (+5 行，trace context 传播)
│   └── tools/
├── providers/           (不变)
├── channels/            (不变)
├── session/             (不变)
├── config/
│   └── schema.py        (新增 ObservabilityConfig)
├── utils/
│   └── progress_events.py (不变)
│
├── tracing/             ← 新包
│   ├── __init__.py      # 公开 API
│   ├── models.py        # Span, SpanKind, SpanStatus, SpanEvent, SpanLink
│   ├── context.py       # TraceContext (contextvars 传播)
│   ├── trace_hook.py    # TraceHook(AgentHook)
│   ├── collector.py     # TraceCollector (span 树管理)
│   ├── store.py         # JsonlTraceStore, SqliteTraceStore
│   ├── metrics.py       # MetricsAccumulator
│   └── exporter.py      # OtlpExporter (optional)
│
└── tests/
    └── tracing/         ← 新测试目录
        ├── test_trace_hook.py
        ├── test_store.py
        └── test_metrics.py
```

---

## 附录 A：与外部平台兼容性映射

| OTel Concept | nanobot Tracing | Langfuse | Phoenix | Jaeger |
|-------------|-----------------|----------|---------|--------|
| Trace | `trace_id` (32 hex) | Trace | Trace | Trace |
| Span | `Span` dataclass | Observation | Span | Span |
| SpanKind | `SpanKind` enum | type: "span" / "generation" | span_kind | kind |
| Events | `SpanEvent` | N/A | events | logs |
| Attributes | `attributes: dict` | metadata / usage | attributes | tags |
| Status | `SpanStatus` | level (ERROR) | status_code | status |
| Session | `session_key` | session_id | N/A | tag |

## 附录 B：实现优先级

| Phase | 内容 | 预计工作量 |
|-------|------|-----------|
| Phase 1 | `models.py` + `context.py` + `trace_hook.py` + `collector.py` | 2-3 天 |
| Phase 2 | `store.py` (JSONL) + 基础 E2E | 1-2 天 |
| Phase 3 | `metrics.py` + `store.py` (SQLite) | 1-2 天 |
| Phase 4 | `exporter.py` (OTLP) | 1 天 |
| Phase 5 | WebUI 集成（timeline 面板） | 3-5 天 |
