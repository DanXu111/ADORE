# Knowledge Base

This document records every change made to this project, including the reasoning and context behind each decision. It is maintained automatically — do not edit manually.

---

## [2026-05-31 14:00] Agent Observability Platform 完整设计文档

**Type**: docs
**Files changed**:
- `docs/observability-platform-design.md` — 新增，完整设计文档

**Why**: 用户计划在 nanobot 上构建 Agent Observability Platform 以增强简历竞争力。在写代码之前，先完成完整架构设计，确保方向正确。设计覆盖：Hook 生命周期分析、Trace/Span 模型、存储层、指标、时间线、DAG 关系、代码改动计划。

**Notes**: 设计文档包含 9 个章节和 2 个附录。核心结论：(1) 现有 AgentHook + CompositeHook 机制已足够支撑 tracing，无需改 runner/loop；(2) 新增代码量约 1360 行 Python + 380 行测试；(3) 分 5 个 Phase 实现，Phase 1-2 即可产出可用的本地 tracing。
