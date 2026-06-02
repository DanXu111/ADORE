# Knowledge Base

This document records every change made to this project, including the reasoning and context behind each decision. It is maintained automatically — do not edit manually.

## [2026-06-02] README polish + database MCP server

**Type**: docs / feat
**Files changed**:
- `README.md` — redesigned layout with side-by-side overview table, database MCP server section (4 tools, security features, usage), architecture diagram, project structure
- `.gitignore` — added `*.db`, `*.db-journal`, `*.db-wal`, `*.db-shm`, `*.jsonl`, `audit.log`, `.history/` to prevent runtime artifacts from being tracked
- `db_server.py` — new secure database MCP server: 4 tools (query_database, list_tables, describe_table, get_statistics), SQL injection detection (12 patterns), dangerous keyword block, read-only mode, timeout, concurrency control, audit logging, JSON-RPC over stdin/stdout
- `docs/db_server.md` — documentation for the database MCP server

**Why**: The README needed a cohesive structure that reflects both the observability platform and the agent framework. The database MCP server adds a practical data-access capability that any MCP-compatible agent can use to query SQLite databases securely.

---

## [2026-06-02] Rebrand README as ADORE

**Type**: docs
**Files changed**:
- `README.md` — complete rewrite: rebranded as ADORE (Agent Data Operations, Retrieval & Observability Engine), documented full observability platform (trace collection, timeline, graph, metrics, memory trace, OTel export, WebUI dashboard), architecture diagram, project structure

**Why**: Reposition the project around its observability capabilities while keeping the agent framework context.

---

## [2026-06-02] Phase 8: OpenTelemetry Integration with OTLP and Langfuse Exporters

**Type**: feat
**Files changed**:
- `nanobot/config/schema.py` — added `ExporterConfig` Pydantic model (enabled, type, endpoint, public_key, secret_key, timeout_s, max_retries, headers); wired into `ObservabilityConfig`
- `nanobot/tracing/exporters/__init__.py` — empty package marker
- `nanobot/tracing/exporters/metrics.py` — `ExporterMetrics` dataclass (success/failure count, latency tracking, snapshot())
- `nanobot/tracing/exporters/otlp_mapper.py` — `OtlpSpanMapper.build()` converts Span→OTLP JSON ResourceSpans dict, truncates 32-char UUIDs to 16-char for OTLP compliance
- `nanobot/tracing/exporters/otlp_exporter.py` — `OtlpExporter` HTTP/JSON POST to `/v1/traces`, retries 5xx with exponential backoff, no protobuf dependency
- `nanobot/tracing/exporters/langfuse_exporter.py` — `LangfuseExporter` using langfuse Python SDK (optional dependency)
- `nanobot/tracing/exporters/factory.py` — `create_exporter(config)` dispatches by config.type (otlp/langfuse)
- `nanobot/tracing/collector.py` — added `exporter` param; `_write_span()` fans out to `exporter.export(span)` alongside `store.write(span)`
- `nanobot/agent/loop.py` — creates exporter via factory when observability is enabled, passes to TraceCollector
- `nanobot/api/exporters.py` — `GET /api/exporters` endpoint returning status/config/metrics
- `nanobot/api/server.py` — registers exporter routes, stores exporter in app dict
- `nanobot/cli/commands.py` — wires exporter through to create_app and ChannelManager
- `nanobot/channels/websocket.py` — dispatches `/api/exporters` gateway route
- `nanobot/channels/manager.py` — passes exporter through to WebSocket channel
- `nanobot/tracing/__init__.py` — exports `create_exporter`
- `pyproject.toml` — added `langfuse` optional dependency group
- `webui/src/lib/types.ts` — added ExporterMetrics, ExporterConfig, ExporterStatus interfaces
- `webui/src/lib/api.ts` — added `fetchExporterStatus()`
- `webui/src/features/observability/hooks/useExporter.ts` — polling hook (10s interval)
- `webui/src/features/observability/ExporterView.tsx` — status cards grid (success/failure/rate/latency/last error)
- `webui/src/features/observability/ObservabilityView.tsx` — added "exporters" tab
- 7 test files — 52 backend tests + 5 frontend tests, all passing

**Why**: Makes nanobot's observability platform interoperable with the broader OTel ecosystem. One OTLP exporter covers Phoenix, Jaeger, Grafana Tempo, and any OTLP-compatible collector. Langfuse is handled separately since it uses its own SDK. The lightweight approach (hand-built OTLP JSON, httpx POST) avoids pulling in the full opentelemetry-sdk dependency tree.

**Notes**: Phoenix uses port :6006, Jaeger/Tempo use :4318. No schema changes required — Span/SpanEvent/SpanLink already mirrored OTel concepts. Fire-and-forget export pattern (loop.create_task) matches existing store.write pattern. Fix in agent/loop.py: added null guard for tools_config before accessing observability to handle tests that pass None.

---

## [2026-06-02] Fix: UUID-based span_id to prevent cross-trace overwrite

**Type**: fix
**Files changed**:
- `nanobot/tracing/collector.py` — replaced counter-based `_next_span_id()` with `uuid.uuid4().hex`; removed `_counter` field
- `tests/tracing/test_memory_spans.py` — updated `len(span_id)` assertion from 16 to 32

**Why**: Each `TraceCollector` started its counter at 1, generating span IDs `0000000000000001`, `0000000000000002`, etc. The spans table uses `INSERT OR REPLACE` with `span_id` as PRIMARY KEY, so every new trace silently overwrote all spans from previous traces. Only the most recent trace retained its actual spans; 48 older traces had non-zero `span_count` but 0 actual span rows. This caused the frontend to show "Failed to load graph" / "Failed to load timeline" for all but the latest trace.

**Notes**: Already-corrupted databases cannot be recovered — the old span data is permanently lost. New traces going forward are safe from cross-trace overwrite.

---

## [2026-06-02] Phase 7: Workflow DAG & Agent Graph Visualization

**Type**: feat
**Files changed**:
- `nanobot/tracing/graph/builder.py` — GraphBuilder: spans-to-DAG transform with BFS layout, classifies spans into root/iteration/llm/tool/dream/memory/other node types
- `nanobot/tracing/graph/__init__.py` — empty package marker
- `nanobot/tracing/trace_service.py` — added `get_graph()` method delegating to GraphBuilder
- `nanobot/api/traces.py` — added `/api/traces/{trace_id}/graph` handler (registered before `/{trace_id}` to prevent path capture)
- `nanobot/channels/websocket.py` — added `/api/traces/{trace_id}/graph` gateway dispatch (before `/timeline` match)
- `webui/src/lib/types.ts` — added GraphNodeData, GraphNode, GraphEdge, GraphPayload types
- `webui/src/lib/api.ts` — added `fetchGraph(token, traceId, base?)`
- `webui/src/features/observability/hooks/useGraph.ts` — one-shot fetch hook following useTrace pattern
- `webui/src/features/observability/graph/nodes/*.tsx` — 7 custom React Flow node components (Root, Iteration, LLM, Tool, Dream, Memory, Default)
- `webui/src/features/observability/graph/nodeTypes.ts` — type-to-component registry
- `webui/src/features/observability/GraphView.tsx` — React Flow canvas with Background, Controls, MiniMap, fitView
- `webui/src/features/observability/ObservabilityView.tsx` — added "Graph" tab, shares TraceList sidebar with Traces tab
- `webui/package.json` — added `@xyflow/react` dependency
- `tests/tracing/test_graph_builder.py` — 8 tests (tree build, classify, data extraction, layout, orphan, empty, none, error status)
- `tests/api/test_trace_api.py` — +2 tests (get_graph, get_graph_not_found)
- `webui/src/tests/GraphView.test.tsx` — 5 tests (placeholder, loading, error, renders graph, empty nodes)

**Why**: Phase 7 of the Agent Observability Platform adds Phoenix/LangGraph Studio-style execution graph visualization. The GraphBuilder reads from the existing spans table (zero schema changes) and produces typed nodes+edges with server-computed BFS layout. React Flow provides zoom/pan/controls/MiniMap without needing to implement drag behavior from scratch. The graph tab shares the TraceList sidebar with the Traces tab for consistent navigation.

**Notes**: Subagent internal execution is not visible in the graph because `_SubagentHook` does not create trace spans — only the parent's `tool.exec` spawn span appears. Dream traces are independent (own trace_id, session_key="dream") and appear in the trace list alongside normal traces. The @xyflow/react NodeProps generic expects a Node type, not a data type, so node components cast data through `unknown`. BFS layout is server-computed to avoid adding dagre as a client dependency. All 149 backend tracing+API tests and all 323 frontend tests pass.

---

## [2026-06-02] Phase 6: Memory Trace Instrumentation

**Type**: feat
**Files changed**:
- `nanobot/tracing/collector.py` — added `write_child_span()` public method for fire-and-forget child span creation
- `nanobot/agent/loop.py` — moved collector creation from `_state_run` to `_state_build`; wraps consolidation and history retrieval with `memory.consolidate` / `memory.retrieve` spans; added `collector` field to `TurnContext`
- `nanobot/agent/memory.py` — `Consolidator.archive()` accepts optional `collector` kwarg and wraps LLM call with `llm.call` child span; `Dream.run()` creates standalone TraceCollector with `dream.analysis` / `dream.execution` spans
- `nanobot/tracing/metrics_repository.py` — added `get_memory_aggregation(since_ns)` with SQL aggregation for memory.* and dream.* spans
- `nanobot/tracing/metrics_engine.py` — added `get_memory_metrics(time_range)` delegating to repo
- `nanobot/api/metrics.py` — added `/api/metrics/memory` route and handler
- `nanobot/channels/websocket.py` — added `/api/metrics/memory` gateway dispatch before catch-all
- `webui/src/lib/types.ts` — added `MemoryMetrics` interface
- `webui/src/lib/api.ts` — added `fetchMemoryMetrics(token, timeRange, base)`
- `webui/src/features/observability/hooks/useMemory.ts` — React hook with 10s polling via `useClient()` token
- `webui/src/features/observability/MemoryView.tsx` — Memory tab with time range selector, 4 overview cards, and activity description
- `webui/src/features/observability/ObservabilityView.tsx` — added "memory" tab
- `tests/tracing/test_memory_spans.py` — 7 tests for `write_child_span()` (creates span, custom parent, timestamps, llm_call kind, empty attrs, unique ids, default parent)
- `tests/tracing/test_memory_metrics.py` — 7 tests (empty aggregation, retrieval count, consolidation count, dream aggregation, time filter, engine delegation)
- `tests/api/test_memory_metrics_api.py` — 3 tests (returns data, with time_range, default time_range)
- `webui/src/tests/MemoryView.test.tsx` — 5 tests (time range buttons, overview cards, activity section, loading state, time range switch)

**Why**: Phase 6 of the Agent Observability Platform makes Memory System operations first-class spans on par with `llm.call` and `tool.exec`. Collector lifecycle was restructured from `_state_run` to `_state_build` so operations occurring before the LLM turn (consolidation, history retrieval) can be traced. Dream creates its own standalone collector with `session_key="dream"` since it runs as a cron job independent of user turns. Background consolidation was intentionally left untraced due to ContextVar not propagating across asyncio tasks.

**Notes**: SQLite `json_extract` requires bracket notation for keys with dots: `$."memory.messages_archived"`. SQL AND/OR precedence requires parentheses around OR conditions: `WHERE (name LIKE 'memory.%' OR name LIKE 'dream.%') AND start_time_ns >= ?`. `write_child_span` uses `asyncio.create_task` for async writes, so tests cannot assert on `store.write.call_count` synchronously. All 139 backend tracing+API tests and all 318 frontend tests pass.

---

## [2026-06-01] Phase 5: Metrics Engine + API + Dashboard

**Type**: feat
**Files changed**:
- `nanobot/tracing/metrics_repository.py` — SQL aggregation layer (global/tool/model/session/trend queries from spans table)
- `nanobot/tracing/metrics_engine.py` — business logic (P50/P95 percentile calc, success_rate, time_range resolution)
- `nanobot/tracing/trace_service.py` — added `metrics_engine` attribute
- `nanobot/api/metrics.py` — 7 aiohttp handlers + route registration for /api/metrics/*
- `nanobot/api/server.py` — wired MetricsEngine creation and route registration in create_app()
- `nanobot/channels/websocket.py` — added _dispatch_metrics_api_route for gateway dispatch
- `nanobot/cli/commands.py` — wired MetricsEngine in _run_gateway() startup
- `nanobot/tracing/__init__.py` — exported MetricsEngine, MetricsRepository
- `webui/src/lib/types.ts` — added GlobalMetrics, ToolMetric, ModelMetric, SessionMetric, TrendBucket types
- `webui/src/lib/api.ts` — added 7 fetch functions (fetchGlobalMetrics, fetchToolMetrics, etc.)
- `webui/src/features/observability/hooks/useMetrics.ts` — React hook with polling, time_range support
- `webui/src/features/observability/MetricsView.tsx` — main container with time range selector
- `webui/src/features/observability/OverviewCards.tsx` — 8 stat cards in 4-column grid
- `webui/src/features/observability/ToolMetricsTable.tsx` — tool rankings table
- `webui/src/features/observability/ModelMetricsTable.tsx` — model rankings table
- `webui/src/features/observability/TrendChart.tsx` — pure CSS bar chart for trend data
- `webui/src/features/observability/ObservabilityView.tsx` — added Traces|Metrics tab bar
- `tests/tracing/test_metrics_repository.py` — 10 tests with real in-memory SQLite data
- `tests/tracing/test_metrics_engine.py` — 14 tests (5 time range + 4 percentile + 7 engine methods)
- `tests/api/test_metrics_api.py` — 9 tests with mocked MetricsEngine + aiohttp TestClient
- `webui/src/tests/MetricsView.test.tsx` — 5 tests (time range buttons, overview cards, tables, click)

**Why**: Phase 5 of the Agent Observability Platform. Metrics are computed from existing Span data with zero schema changes to TraceHook/Span/Collector. The layered architecture (Repository → Engine → API → Dashboard) mirrors Phase 3-4 patterns. Tool latencies are stored as sorted lists so percentiles can be calculated in Python without requiring SQL window functions.

**Notes**: JSON keys with dots (e.g., `tool.name`, `llm.usage.prompt_tokens`) require bracket notation in SQLite json_extract: `$."tool.name"`. The ON CONFLICT clause in sqlite_store.py only updates start/end timestamps and status — not session_key — so tests must write parent spans (with resource) before child spans. P50/P95 calculation uses `int(len * pct / 100)` index which produces 1-indexed percentiles.

---

## [2026-06-01] Phase 4: React Observability Dashboard + Gateway Trace Dispatch

**Type**: feat
**Files changed**:
- `nanobot/tracing/trace_service.py` — 新增 framework-agnostic TraceService，包装 Repository + TimelineBuilder
- `nanobot/api/traces.py` — 重构 handlers，改用 TraceService 实例
- `nanobot/api/server.py` — create_app 中创建 TraceService 传入 register_trace_routes
- `nanobot/channels/websocket.py` — 新增 _dispatch_trace_api_route()，gateway 支持 /api/traces
- `nanobot/channels/manager.py` — 新增 trace_service 参数，注入 WebSocketChannel
- `nanobot/cli/commands.py` — _run_gateway() 中创建 TraceService 传入 ChannelManager
- `nanobot/tracing/__init__.py` — 导出 TraceService
- `webui/src/lib/api.ts` — 新增 fetchTraces、fetchTrace、fetchTimeline
- `webui/src/lib/types.ts` — 新增 TraceListItem、TraceTree、TimelinePayload 等类型
- `webui/src/features/observability/` — 6 个组件 + 3 个 hooks（纯 div Timeline，无图表库）
- `webui/src/App.tsx` — ShellView 扩展 observability 视图
- `webui/src/components/Sidebar.tsx` — 新增 Observability 导航按钮
- `webui/src/i18n/locales/*/common.json` — 9 个 locale 新增 sidebar.observability key
- `tests/tracing/test_trace_service.py` — 6 个测试
- `tests/api/test_trace_api.py` — 更新 fixture 使用 TraceService 包装
- `webui/src/tests/ObservabilityView.test.tsx` — 3 个测试
- `webui/src/tests/TraceList.test.tsx` — 5 个测试
- `webui/src/tests/Timeline.test.tsx` — 6 个测试

**Why**: Phase 3 的 trace API 仅在 `nanobot serve`（独立 aiohttp server）可用，WebUI 通过 `nanobot gateway` 访问时会返回 404。Gateway 使用完全不同的 HTTP dispatch 机制（WsRequest → Response），必须单独处理。解决方案：
1. 抽取 TraceService 去框架依赖，aiohttp handler 和 gateway dispatch 共享同一查询逻辑
2. Gateway dispatch 使用 regex 路由匹配（/api/traces、/api/traces/{id}、/api/traces/{id}/timeline）
3. 仅在 agent 使用 SQLite trace store 时注册路由，JSONL backend 不启用
4. Timeline 使用纯 CSS 计算 left/width 百分比，无重型图表库
5. useTraces hook 每 5 秒自动刷新，支持 cancelled pattern 避免竞态

**Notes**: 87 后端测试 + 308 前端测试全部通过。零修改 TraceHook、Collector、Span Schema、SQLite Schema、Repository、TimelineBuilder。Gateway trace 路由仅在 `backend=sqlite` 时工作。

---

## [2026-06-01] Phase 3: Phoenix-style Timeline API

**Type**: feat
**Files changed**:
- `nanobot/tracing/timeline.py` — 新增 TimelineBuilder（depth track、summary 聚合、tracks 展平）
- `nanobot/api/traces.py` — 新增 3 个 aiohttp handler + register_trace_routes()
- `nanobot/api/server.py` — create_app() 新增可选 trace_repo 参数
- `nanobot/cli/commands.py` — serve 命令中创建 TraceRepository 传入 create_app
- `nanobot/agent/loop.py` — 新增 trace_store 属性暴露内部 store
- `nanobot/tracing/sqlite_store.py` — 新增 count_traces() 方法
- `nanobot/tracing/repository.py` — 新增 count_traces()，list_recent_traces 新增 duration_ms
- `tests/tracing/test_timeline_builder.py` — 10 个测试
- `tests/api/test_trace_api.py` — 6 个测试

**Why**: 在 Phase 1/2 基础上构建查询 API，将 trace 数据暴露为 HTTP 接口。核心设计：
1. TimelineBuilder 纯数据转换，输入 trace tree，输出 Phoenix-style flat timeline
2. depth 通过 parent_span_id 递归计算，overhead_ms clamp 到 0 处理 span 重叠
3. 项目使用 aiohttp 而非 FastAPI，handler 通过 request.app["trace_repo"] 获取依赖
4. serve 命令仅在 backend=sqlite 时创建 TraceRepository 并注册路由
5. 零修改 TraceHook、Collector、Span Schema、SQLite Schema

**Notes**: 91/91 测试通过（65 Phase 1/2 + 16 new + 10 agent 回归）。Timeline API 仅对 SQLite backend 可用。

---

## [2026-05-31 17:15] SQLite Trace Store + Repository 查询层

**Type**: feat
**Files changed**:
- `nanobot/tracing/sqlite_store.py` — 新增 SqliteTraceStore（WAL 模式、asyncio.Lock、6 个索引）
- `nanobot/tracing/repository.py` — 新增 TraceRepository（trace tree、summary、search）
- `nanobot/tracing/factory.py` — 新增 create_store() 工厂函数，按 backend 配置选择 store
- `nanobot/tracing/store.py` — 新增 TraceStore Protocol，JsonlTraceStore 实现该协议
- `nanobot/tracing/collector.py` — store 参数类型从 JsonlTraceStore 改为 TraceStore Protocol
- `nanobot/tracing/__init__.py` — 导出 SqliteTraceStore、TraceRepository、TraceStore、create_store
- `nanobot/agent/loop.py` — 用 create_store() 替换硬编码的 JsonlTraceStore(...)
- `nanobot/config/schema.py` — ObservabilityConfig 新增 backend 字段（默认 "jsonl"）
- `tests/tracing/test_sqlite_store.py` — 10 个测试（write、并发、分页、search）
- `tests/tracing/test_repository.py` — 5 个测试（tree、summary、list、missing）

**Why**: Phase 2 为 tracing 系统增加了 SQLite 持久化和查询能力。核心设计：
1. traces 表用 UPSERT + MIN/MAX 自动维护聚合信息，无需单独创建 trace
2. spans 表核心字段建索引（trace_id、parent_span_id、name、kind、start），嵌套结构存 JSON 列
3. Repository 封装所有 SQL，未来 Timeline API 直接调用 Repository
4. backend 默认 "jsonl" 保持向后兼容，用户改配置即可切换到 sqlite
5. 零新依赖：仅用 Python 标准库 sqlite3 + asyncio.Lock

**Notes**: 81/81 测试通过（50 Phase 1 + 15 Phase 2 + 16 agent 回归）。traces 表 end_time_ns 用 MAX 聚合避免被后续 span 覆写。

---

## [2026-05-31 16:30] Agent Observability Tracing 实现及测试

**Type**: feat
**Files changed**:
- `nanobot/tracing/__init__.py` — 包入口，延迟加载 TraceHook 避免 tiktoken 依赖链
- `nanobot/tracing/models.py` — Span/SpanKind/SpanStatus/SpanEvent/SpanLink 数据模型
- `nanobot/tracing/context.py` — ContextVar 驱动的 trace context 传播和快照
- `nanobot/tracing/store.py` — 异步 JSONL append-only 存储，含 asyncio.Lock
- `nanobot/tracing/metrics.py` — 内存 MetricsAccumulator 聚合
- `nanobot/tracing/collector.py` — TraceCollector 管理 span 生命周期
- `nanobot/tracing/trace_hook.py` — TraceHook(AgentHook) 桥接 runner 事件到 span
- `nanobot/agent/loop.py` — +23 行：TraceStore 创建 + collector 生命周期
- `nanobot/agent/subagent.py` — +23 行：capture/restore trace context 实现父子链
- `nanobot/config/schema.py` — +10 行：ObservabilityConfig 配置模型
- `tests/tracing/*` — 50 个测试覆盖全部模块和集成场景

**Why**: 基于现有 AgentHook 生命周期实现零侵入 tracing。核心设计选择：
1. TraceHook 晚于 AgentProgressHook 在 CompositeHook 链中注册，确保进度 UI 不受影响
2. reraise=False 确保 trace 错误不会中断 agent 主流程
3. ContextVar 快照模式实现 subagent 父-子 trace 链接
4. JSONL append-only 写入，asyncio.Lock 保护并发，崩溃安全
5. 延迟加载 TraceHook 避免 tiktoken 导入链污染基础导入

**Notes**: 
- 50/50 测试通过
- 已验证 import 链正确（基础模块导入不触发 tiktoken 依赖）
- 已知限制：`_request_finalization_retry` 是 runner 中唯一不触发 hook 的 LLM 调用，collector 通过幂等 finish_llm_call 处理

---

## [2026-05-31 14:00] Agent Observability Platform 完整设计文档

**Type**: docs
**Files changed**:
- `docs/observability-platform-design.md` — 新增，完整设计文档

**Why**: 用户计划在 nanobot 上构建 Agent Observability Platform 以增强简历竞争力。在写代码之前，先完成完整架构设计，确保方向正确。设计覆盖：Hook 生命周期分析、Trace/Span 模型、存储层、指标、时间线、DAG 关系、代码改动计划。

**Notes**: 设计文档包含 9 个章节和 2 个附录。核心结论：(1) 现有 AgentHook + CompositeHook 机制已足够支撑 tracing，无需改 runner/loop；(2) 新增代码量约 1360 行 Python + 380 行测试；(3) 分 5 个 Phase 实现，Phase 1-2 即可产出可用的本地 tracing。
