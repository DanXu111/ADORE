"""SQLite trace store with query support."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from nanobot.tracing.models import Span


class SqliteTraceStore:
    def __init__(self, path: Path) -> None:
        if not path.suffix:
            path = path / "traces.db"
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        return {k: row[k] for k in row.keys()}

    def _init_db(self) -> None:
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS traces (
                trace_id     TEXT PRIMARY KEY,
                session_key  TEXT NOT NULL DEFAULT '',
                channel      TEXT DEFAULT '',
                start_time_ns INTEGER NOT NULL DEFAULT 0,
                end_time_ns   INTEGER DEFAULT 0,
                status_code  INTEGER DEFAULT 0,
                status_desc  TEXT DEFAULT '',
                span_count   INTEGER DEFAULT 0,
                created_at   TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS spans (
                span_id         TEXT PRIMARY KEY,
                trace_id        TEXT NOT NULL,
                parent_span_id  TEXT,
                name            TEXT NOT NULL,
                kind            TEXT NOT NULL,
                start_time_ns   INTEGER NOT NULL,
                end_time_ns     INTEGER DEFAULT 0,
                duration_ms     INTEGER DEFAULT 0,
                status_code     INTEGER DEFAULT 0,
                status_desc     TEXT DEFAULT '',
                attributes_json TEXT DEFAULT '{}',
                events_json     TEXT DEFAULT '[]',
                links_json      TEXT DEFAULT '[]',
                resource_json   TEXT DEFAULT '{}'
            );

            CREATE INDEX IF NOT EXISTS idx_spans_trace  ON spans(trace_id);
            CREATE INDEX IF NOT EXISTS idx_spans_parent ON spans(parent_span_id);
            CREATE INDEX IF NOT EXISTS idx_spans_name   ON spans(name);
            CREATE INDEX IF NOT EXISTS idx_spans_kind   ON spans(kind);
            CREATE INDEX IF NOT EXISTS idx_spans_start  ON spans(start_time_ns);
            CREATE INDEX IF NOT EXISTS idx_traces_start ON traces(start_time_ns);
            CREATE INDEX IF NOT EXISTS idx_traces_session ON traces(session_key);
        """)
        conn.commit()
        self._conn = conn

    async def write(self, span: Span) -> None:
        d = asdict(span)
        trace_id = d["trace_id"]
        span_id = d["span_id"]
        status = d.get("status", {})
        start_ns = d.get("start_time_ns", 0)
        end_ns = d.get("end_time_ns", 0)
        duration_ms = (end_ns - start_ns) // 1_000_000 if end_ns and start_ns else 0
        resource = d.get("resource", {})

        async with self._lock:
            conn = self._conn
            conn.execute(
                """INSERT OR REPLACE INTO spans
                   (span_id, trace_id, parent_span_id, name, kind,
                    start_time_ns, end_time_ns, duration_ms,
                    status_code, status_desc,
                    attributes_json, events_json, links_json, resource_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    span_id,
                    trace_id,
                    d.get("parent_span_id"),
                    d["name"],
                    d["kind"],
                    start_ns,
                    end_ns,
                    duration_ms,
                    status.get("code", 0),
                    status.get("description", ""),
                    json.dumps(d.get("attributes", {}), default=str, ensure_ascii=False),
                    json.dumps(d.get("events", []), default=str, ensure_ascii=False),
                    json.dumps(d.get("links", []), default=str, ensure_ascii=False),
                    json.dumps(resource, default=str, ensure_ascii=False),
                ),
            )
            # Upsert trace-level row
            session_key = resource.get("session.key", "")
            channel = resource.get("channel", "")
            conn.execute(
                """INSERT INTO traces (trace_id, session_key, channel, start_time_ns, end_time_ns,
                   status_code, status_desc, span_count)
                   VALUES (?, ?, ?, ?, ?, ?, ?,
                     (SELECT COUNT(*) FROM spans WHERE trace_id = ?))
                   ON CONFLICT(trace_id) DO UPDATE SET
                     start_time_ns = MIN(traces.start_time_ns, excluded.start_time_ns),
                     end_time_ns = MAX(traces.end_time_ns, excluded.end_time_ns),
                     status_code = excluded.status_code,
                     status_desc = excluded.status_desc,
                     span_count = (SELECT COUNT(*) FROM spans WHERE trace_id = excluded.trace_id)""",
                (
                    trace_id, session_key, channel,
                    start_ns, end_ns,
                    status.get("code", 0), status.get("description", ""),
                    trace_id,
                ),
            )
            conn.commit()

    async def get_trace(self, trace_id: str) -> dict | None:
        async with self._lock:
            row = self._conn.execute(
                "SELECT * FROM traces WHERE trace_id = ?", (trace_id,)
            ).fetchone()
        if row is None:
            return None
        return self._row_to_dict(row)

    async def get_span(self, span_id: str) -> dict | None:
        async with self._lock:
            row = self._conn.execute(
                "SELECT * FROM spans WHERE span_id = ?", (span_id,)
            ).fetchone()
        if row is None:
            return None
        return self._row_to_dict(row)

    async def get_spans_by_trace(self, trace_id: str) -> list[dict]:
        async with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM spans WHERE trace_id = ? ORDER BY start_time_ns",
                (trace_id,),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    async def count_traces(self) -> int:
        async with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM traces").fetchone()
        return row[0]

    async def list_traces(self, limit: int = 100, offset: int = 0) -> list[dict]:
        async with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM traces ORDER BY start_time_ns DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    async def search_traces(
        self,
        *,
        session_key: str | None = None,
        status: str | None = None,
        start_time_ns: int | None = None,
        end_time_ns: int | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        where = []
        params: list = []
        if session_key is not None:
            where.append("session_key = ?")
            params.append(session_key)
        if status == "ok":
            where.append("status_code = 1")
        elif status == "error":
            where.append("status_code = 2")
        if start_time_ns is not None:
            where.append("start_time_ns >= ?")
            params.append(start_time_ns)
        if end_time_ns is not None:
            where.append("end_time_ns <= ?")
            params.append(end_time_ns)

        query = "SELECT * FROM traces"
        if where:
            query += " WHERE " + " AND ".join(where)
        query += " ORDER BY start_time_ns DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        async with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_dict(r) for r in rows]
