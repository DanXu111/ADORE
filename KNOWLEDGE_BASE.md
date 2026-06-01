# Knowledge Base

This document records every change made to this project, including the reasoning and context behind each decision. It is maintained automatically — do not edit manually.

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
