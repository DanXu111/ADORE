<div align="center">
  <h1>ADORE</h1>
  <h3><b>A</b>gent <b>D</b>ata <b>O</b>perations, <b>R</b>etrieval & <b>O</b>bservability <b>E</b>ngine</h3>

  <p>
    <img src="https://img.shields.io/badge/python-≥3.11-blue?style=flat-square" alt="Python">
    <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="License">
    <img src="https://img.shields.io/badge/OTLP-compatible-8A2BE2?style=flat-square" alt="OTLP">
    <img src="https://img.shields.io/badge/MCP-ready-orange?style=flat-square" alt="MCP">
  </p>
</div>

---

ADORE is an open-source **agent observability platform** with a production-ready AI agent runtime. It instruments every agent turn — LLM calls, tool executions, memory operations — and surfaces the data through a full-stack observability pipeline: tracing → storage → query → visualization → export. Plus a secure database MCP server for attaching SQLite data to any MCP-compatible agent.

---

## 🧭 Overview

<table>
<tr>
<td width="50%">

### 🔭 Observability

- **Trace Collection** — Typed spans for every turn, iteration, LLM call, and tool execution
- **Dual Storage** — JSONL (zero-dependency) + SQLite (indexed, queryable)
- **Timeline API** — Phoenix-style waterfall view of span execution
- **Workflow DAG** — React Flow graph of span relationships
- **Metrics Engine** — Tool, model, session metrics with trend analysis
- **Memory Trace** — Real-time instrumentation of retrieval, consolidation, dream
- **OTLP Export** — No-protobuf HTTP/JSON export to Phoenix, Jaeger, Tempo
- **Langfuse Export** — Native SDK integration for LLM observability
- **WebUI Dashboard** — Five-tab React SPA (Traces · Graph · Metrics · Memory · Exporters)

</td>
<td width="50%">

### 🤖 Agent Runtime

- **Small core loop** — `AgentLoop` is ~2000 lines, no framework bloat
- **15+ LLM providers** — Anthropic, OpenAI, Azure, Bedrock, Copilot, DeepSeek & more
- **Auto-discovery** — Tools and channels discovered via package scan + entry points
- **20+ chat channels** — Telegram, Discord, Slack, Feishu, WeChat, QQ, Matrix & more
- **Dream Memory** — Two-phase consolidation + dream for long-term knowledge
- **Sessions** — Per-session history, auto-compaction, goal state persistence
- **OpenAI-compatible API** — `/v1/chat/completions` and `/v1/models`

</td>
</tr>
</table>

---

## 📸 Screenshots

### Trace List
![Traces](Traces.png)

*Browse all agent turns with session, model, token usage, and status at a glance.*

### Workflow DAG
![Graph](graph.png)

*Visualize the span tree as an interactive DAG — Turn → Iteration → LLM call → Tool execution.*

### Metrics Dashboard
![Metrics](Metric.png)

*Global metrics, per-tool latency, per-model token usage, and trend analysis.*

---

## 🗄️ Database MCP Server

A secure, read-only database query server using the MCP protocol over stdin/stdout — attach any SQLite database to your MCP-compatible agent.

### Tools

| Tool | Description |
|------|-------------|
| `query_database` | Execute read-only SQL queries (SELECT / WITH) |
| `list_tables` | List all tables and views with row counts |
| `describe_table` | Show column names, types, nullability, defaults, indexes |
| `get_statistics` | Row count, distinct values, nulls, min/max/avg per column |

### Security

- **SQL injection detection** — 12 regex patterns covering UNION, OR 1=1, SLEEP, INTO OUTFILE, INFORMATION_SCHEMA, etc.
- **Dangerous keyword block** — DROP, DELETE, UPDATE, INSERT, ALTER, TRUNCATE, EXEC, ATTACH
- **Multi-statement prevention** — Semicolon-split with single-statement enforcement
- **Read-only mode** — Opens SQLite with `mode=ro` URI
- **Query timeout** — Configurable via `QUERY_TIMEOUT` env var (default 30s)
- **Row limit** — Configurable via `MAX_ROWS` (default 1000)
- **Concurrency control** — Semaphore-based, configurable via `MAX_CONCURRENT` (default 5)
- **Full audit logging** — JSONL audit trail for all queries and blocked attempts

### Usage

```bash
# Configuration via environment variables
export DB_PATH=business.db
export QUERY_TIMEOUT=30
export MAX_ROWS=1000
export AUDIT_LOG_PATH=audit.log

# Create sample database
python db_server.py --init-db

# Run security tests (11 test cases)
python db_server.py --test

# Start MCP server (reads from stdin, writes to stdout)
python db_server.py
```

Configure in your agent's MCP server list:

```json
{
  "mcpServers": {
    "database": {
      "command": "python",
      "args": ["db_server.py"],
      "env": {
        "DB_PATH": "/path/to/your/database.db"
      }
    }
  }
}
```

---

## 🚀 Quick Start

```bash
pip install -e .
nanobot onboard
nanobot gateway          # API + WebUI + channels
# or: nanobot agent      # terminal chat
```

Minimal `~/.nanobot/config.json`:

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
  }
}
```

Enable observability:

```json
{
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

## 🏗️ Architecture

```
Channels (Telegram, Discord, Slack, Feishu, WeChat, ...)
    │
    ▼
MessageBus ──► AgentLoop ──► AgentRunner ──► LLM Provider
                   │                │
                   ▼                ▼
              TraceCollector    Tool Executor
              (span lifecycle)  (shell, web, MCP, cron, ...)
                   │
          ┌────────┼────────┐
          ▼        ▼        ▼
       JSONL    SQLite    OTLP Exporter
       Store    Store     (Phoenix/Jaeger/Tempo)
          │        │
          ▼        ▼
     TraceService ──► REST API ──► WebUI Dashboard
     (query layer)   /api/traces    (React SPA)
                     /api/metrics
                     /api/exporters

Database MCP Server
  stdin/stdout (JSON-RPC) ──► any MCP-compatible agent
```

---

## 📦 Project Structure

```
├── db_server.py              # Database MCP Server (secure SQLite query)
├── nanobot/
│   ├── agent/                # Core loop, runner, tools, memory, hooks
│   ├── api/                  # REST API: traces, metrics, exporters
│   ├── channels/             # 20+ chat platform adapters
│   ├── cli/                  # CLI (typer)
│   ├── config/               # Pydantic schema + loader
│   ├── providers/            # 15+ LLM provider backends
│   ├── session/              # History, compaction, goal state
│   └── tracing/              # Observability platform
│       ├── collector.py      # Span lifecycle
│       ├── store.py          # JSONL append-only store
│       ├── sqlite_store.py   # SQLite indexed store
│       ├── repository.py     # Trace query layer
│       ├── timeline.py       # Phoenix-style waterfall
│       ├── metrics_engine.py # Metrics aggregation
│       ├── memory.py         # Memory trace instrumentation
│       ├── trace_service.py  # Aggregated service layer
│       ├── exporters/        # OTLP + Langfuse exporters
│       └── graph/            # Workflow DAG builder
├── webui/                    # React SPA (Vite, shadcn/ui, React Flow)
├── tests/                    # pytest (3868+ tests)
└── docs/                     # Documentation
```

---

## 🧪 Development

```bash
# Python
pytest tests/ -v              # Run test suite
ruff check nanobot/           # Lint

# WebUI
cd webui && bun run dev       # Dev server (HMR, proxies to gateway :8765)
cd webui && bun run build     # Production build
cd webui && bun run test      # Frontend tests (vitest)
```

---

## 📄 License

MIT
