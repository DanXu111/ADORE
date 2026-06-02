# ADORE

**A**gent **D**ata **O**perations, **R**etrieval & **O**bservability **E**ngine

<div align="center">
  <p>
    <img src="https://img.shields.io/badge/python-≥3.11-blue" alt="Python">
    <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  </p>
</div>

ADORE is an open-source **Agent Observability Platform** built on top of a lightweight AI agent framework. It provides full-stack tracing, metrics, memory instrumentation, workflow visualization, and OpenTelemetry-compatible export — everything you need to observe, debug, and optimize AI agent behavior.

---

## Observability Platform

ADORE instruments every agent turn end-to-end and surfaces the data through APIs and a React dashboard.

### Trace Collection & Storage

- **Span lifecycle** — Every turn, iteration, LLM call, and tool execution produces a typed `Span` with timing, attributes, events, and parent-child links.
- **Dual storage backends** — JSONL (zero-dependency, append-only) and SQLite (indexed, queryable). Both write fire-and-forget from the collector.
- **Trace repository** — Query traces by session, status, time range; fetch full span trees with one call.

### Timeline API (Phoenix-style)

`GET /api/traces/{trace_id}/timeline` returns a waterfall view of spans ordered by start time, with nesting, duration bars, and status indicators. See exactly when each LLM call and tool execution started and how long it took.

### Workflow DAG Graph

`GET /api/traces/{trace_id}/graph` returns a directed acyclic graph of all spans in a trace — nodes for turns, iterations, LLM calls, tools, and memory operations, with edges showing parent-child and causal relationships. Rendered with React Flow in the WebUI.

### Metrics Engine

`GET /api/metrics` and sub-routes provide:
- **Global** — total turns, iterations, LLM calls, tool executions, error rates
- **Tool breakdown** — per-tool success/failure counts and latencies
- **Model breakdown** — per-model token usage, call counts, costs
- **Session metrics** — per-session aggregates
- **Trends** — latency, token, and success-rate time series with configurable window

### Memory Trace

Real-time instrumentation of the Dream two-phase memory system:
- **Retrieval** — messages fetched, latency per query
- **Consolidation** — messages archived, consolidation runs
- **Dream** — entries processed, dream cycles completed

### OpenTelemetry Export

- **OTLP/HTTP JSON** — Export spans to any OTLP-compatible backend (Phoenix, Jaeger, Grafana Tempo, Datadog) with zero protobuf dependency. Hand-built OTLP JSON payloads via `httpx`.
- **Langfuse** — Native Langfuse SDK integration for LLM observability.
- **Export metrics** — Success/failure counts, latency histograms, last-error tracking, all surfaced in `GET /api/exporters`.

### WebUI Dashboard

React SPA with five observability tabs:

| Tab | What it shows |
|-----|--------------|
| **Traces** | List of recent agent turns with trace ID, session, duration, span count, status |
| **Graph** | DAG visualization of span relationships (React Flow) |
| **Metrics** | Global, tool, model, session metrics with time-range selection |
| **Memory** | Retrieval, consolidation, and dream metrics with activity timeline |
| **Exporters** | Exporter status, success/failure counts, latency, last error |

---

## Agent Framework

The observability platform is built on a production-ready AI agent with:

### Core

- **Small, readable agent loop** — `AgentLoop` receives messages, builds context, calls LLM, executes tools, saves history. The core path is under 2000 lines.
- **Multi-provider LLM** — Anthropic, OpenAI, OpenAI Responses, Azure, Bedrock, GitHub Copilot, OpenAI Codex, DeepSeek, and 10+ more. Auto-detection from API keys.
- **Tool system** — Filesystem, shell (sandboxed), web search/fetch, MCP servers, cron, subagents, image generation, notebook editing. Auto-discovered via package scan.

### Channels

20+ chat platforms supported: Telegram, Discord, Slack, Feishu, WeChat, QQ, WeCom, DingTalk, Matrix, WhatsApp, MoChat, MS Teams, Email, WebSocket, and more.

### Memory

Two-phase Dream memory: **consolidation** (archive old messages) and **dream** (discover patterns, extract knowledge). Atomic writes with fsync durability.

### Sessions

Per-session history with context compaction, TTL-based auto-cleanup, sustained goal state tracking across turns.

### API

OpenAI-compatible `/v1/chat/completions` and `/v1/models` endpoints for programmatic access.

---

## Quick Start

```bash
# Install
pip install -e .

# Interactive setup
nanobot onboard

# Start gateway (serves API + WebUI + channels)
nanobot gateway

# Or chat directly in terminal
nanobot agent
```

Configure `~/.nanobot/config.json`:

```json
{
  "providers": {
    "openrouter": { "apiKey": "sk-or-v1-xxx" }
  },
  "agents": {
    "defaults": {
      "provider": "openrouter",
      "model": "anthropic/claude-opus-4-6"
    }
  },
  "observability": {
    "enabled": true,
    "store": { "type": "sqlite", "path": "~/.nanobot/traces.db" },
    "exporter": {
      "enabled": true,
      "type": "otlp",
      "endpoint": "http://localhost:6006/v1/traces"
    }
  }
}
```

---

## Architecture

```
Channels (Telegram, Discord, Slack, Feishu, ...)
    │
    ▼
MessageBus ──► AgentLoop ──► AgentRunner ──► LLM Provider
                   │                │
                   ▼                ▼
              TraceCollector    Tool Executor
              (span lifecycle)  (shell, web, MCP, ...)
                   │
                   ├──► JSONL / SQLite Store
                   ├──► OTLP Exporter (Phoenix, Jaeger, Tempo)
                   └──► Langfuse Exporter
                   │
                   ▼
              TraceService ──► REST API ──► WebUI Dashboard
              (query layer)    /api/traces    (React SPA)
                               /api/metrics
                               /api/exporters
```

---

## Project Structure

```
nanobot/
├── agent/          # Agent loop, runner, tools, memory, hooks
├── api/            # REST API server + route handlers (traces, metrics, exporters)
├── channels/       # Chat platform adapters (20+)
├── cli/            # CLI entry points
├── config/         # Pydantic config schema + loader
├── providers/      # LLM provider implementations (15+)
├── session/        # Session history, compaction, goal state
├── tracing/        # Observability platform
│   ├── collector.py      # Span lifecycle
│   ├── store.py           # JSONL append-only store
│   ├── sqlite_store.py    # SQLite indexed store
│   ├── repository.py      # Trace query layer
│   ├── trace_service.py   # Aggregated service
│   ├── timeline.py        # Phoenix-style timeline builder
│   ├── metrics_engine.py  # Metrics aggregation
│   ├── memory.py          # Memory trace instrumentation
│   ├── exporters/         # OTLP + Langfuse exporters
│   └── graph/             # Workflow DAG builder
└── webui/          # React SPA (Vite, shadcn/ui, React Flow)
```

---

## Development

```bash
# Python tests
pytest tests/ -v

# Lint
ruff check nanobot/

# WebUI dev server (proxies to gateway :8765)
cd webui && bun run dev
cd webui && bun run test
```

---

## License

MIT
