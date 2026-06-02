"""Metrics repository — SQL aggregation queries over spans/traces tables."""

from __future__ import annotations

from typing import Any

from nanobot.tracing.sqlite_store import SqliteTraceStore


class MetricsRepository:
    def __init__(self, store: SqliteTraceStore) -> None:
        self._store = store

    async def get_global_aggregation(self, since_ns: int | None = None) -> dict:
        time_filter = "WHERE start_time_ns >= ?" if since_ns is not None else ""
        params = (since_ns,) if since_ns is not None else ()

        async with self._store._lock:
            conn = self._store._conn

            trace_count = conn.execute(
                f"SELECT COUNT(*) FROM traces {time_filter}".strip(), params
            ).fetchone()[0]

            span_count = conn.execute(
                f"SELECT COUNT(*) FROM spans {time_filter}".strip(), params
            ).fetchone()[0]

            tool_stats = conn.execute(
                f"""SELECT status_code, COUNT(*)
                    FROM spans
                    WHERE name = 'tool.exec' {"AND start_time_ns >= ?" if since_ns is not None else ""}
                    GROUP BY status_code""",
                params,
            ).fetchall()

            llm_count = conn.execute(
                f"""SELECT COUNT(*)
                    FROM spans
                    WHERE name = 'llm.call' {"AND start_time_ns >= ?" if since_ns is not None else ""}""",
                params,
            ).fetchone()[0]

            token_row = conn.execute(
                f"""SELECT
                      COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.prompt_tokens"')), 0),
                      COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.completion_tokens"')), 0),
                      COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.total_tokens"')), 0)
                    FROM spans
                    WHERE name = 'llm.call' {"AND start_time_ns >= ?" if since_ns is not None else ""}""",
                params,
            ).fetchone()

            error_count = conn.execute(
                f"""SELECT COUNT(*)
                    FROM spans
                    WHERE status_code = 2 {"AND start_time_ns >= ?" if since_ns is not None else ""}""",
                params,
            ).fetchone()[0]

            # Collect all tool latencies for percentile calculations
            tool_latencies = [
                row[0] for row in conn.execute(
                    f"""SELECT duration_ms FROM spans
                        WHERE name = 'tool.exec'
                        {"AND start_time_ns >= ?" if since_ns is not None else ""}
                        ORDER BY duration_ms""",
                    params,
                ).fetchall()
            ]

        tool_success = 0
        tool_failure = 0
        for code, cnt in tool_stats:
            if code == 1:
                tool_success = cnt
            elif code == 2:
                tool_failure = cnt

        return {
            "trace_count": trace_count,
            "span_count": span_count,
            "tool_calls": tool_success + tool_failure,
            "tool_success": tool_success,
            "tool_failure": tool_failure,
            "llm_calls": llm_count,
            "prompt_tokens": int(token_row[0]),
            "completion_tokens": int(token_row[1]),
            "total_tokens": int(token_row[2]),
            "error_count": error_count,
            "tool_latencies": tool_latencies,
        }

    async def get_tool_aggregation(self, since_ns: int | None = None) -> list[dict]:
        time_clause = "AND start_time_ns >= ?" if since_ns is not None else ""
        params = (since_ns,) if since_ns is not None else ()

        async with self._store._lock:
            conn = self._store._conn
            rows = conn.execute(
                f"""SELECT
                      json_extract(attributes_json, '$."tool.name"') AS tool_name,
                      COUNT(*) AS calls,
                      SUM(CASE WHEN status_code = 1 THEN 1 ELSE 0 END) AS success,
                      SUM(CASE WHEN status_code = 2 THEN 1 ELSE 0 END) AS failure,
                      AVG(duration_ms) AS avg_latency_ms
                    FROM spans
                    WHERE json_extract(attributes_json, '$."tool.name"') IS NOT NULL
                      {time_clause}
                    GROUP BY tool_name
                    ORDER BY calls DESC""",
                params,
            ).fetchall()

            # Collect per-tool latencies for p95
            tool_p95: dict[str, list[int]] = {}
            lat_rows = conn.execute(
                f"""SELECT json_extract(attributes_json, '$."tool.name"') AS tool_name, duration_ms
                    FROM spans
                    WHERE json_extract(attributes_json, '$."tool.name"') IS NOT NULL
                      {time_clause}
                    ORDER BY duration_ms""",
                params,
            ).fetchall()
            for r in lat_rows:
                tool_p95.setdefault(r[0], []).append(r[1])

        result = []
        for r in rows:
            name = r[0]
            latencies = tool_p95.get(name, [])
            result.append({
                "tool_name": name,
                "calls": r[1],
                "success": r[2],
                "failure": r[3],
                "avg_latency_ms": round(r[4], 1) if r[4] else 0,
                "p95_latency_ms": _p95(latencies),
            })
        return result

    async def get_model_aggregation(self, since_ns: int | None = None) -> list[dict]:
        time_clause = "AND start_time_ns >= ?" if since_ns is not None else ""
        params = (since_ns,) if since_ns is not None else ()

        async with self._store._lock:
            conn = self._store._conn
            rows = conn.execute(
                f"""SELECT
                      COALESCE(json_extract(attributes_json, '$."llm.provider"'), 'unknown'),
                      COALESCE(json_extract(attributes_json, '$."llm.model"'), 'unknown'),
                      COUNT(*) AS calls,
                      COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.prompt_tokens"')), 0),
                      COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.completion_tokens"')), 0),
                      COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.total_tokens"')), 0),
                      AVG(duration_ms)
                    FROM spans
                    WHERE name = 'llm.call' {time_clause}
                    GROUP BY 1, 2
                    ORDER BY calls DESC""",
                params,
            ).fetchall()

        return [
            {
                "provider": r[0],
                "model": r[1],
                "calls": r[2],
                "prompt_tokens": int(r[3]),
                "completion_tokens": int(r[4]),
                "total_tokens": int(r[5]),
                "avg_latency_ms": round(r[6], 1) if r[6] else 0,
            }
            for r in rows
        ]

    async def get_session_aggregation(self, session_key: str) -> dict | None:
        async with self._store._lock:
            conn = self._store._conn
            trace_count = conn.execute(
                "SELECT COUNT(*) FROM traces WHERE session_key = ?",
                (session_key,),
            ).fetchone()[0]

            if trace_count == 0:
                return None

            tool_calls = conn.execute(
                """SELECT COUNT(*) FROM spans
                   WHERE trace_id IN (SELECT trace_id FROM traces WHERE session_key = ?)
                     AND name = 'tool.exec'""",
                (session_key,),
            ).fetchone()[0]

            llm_calls = conn.execute(
                """SELECT COUNT(*) FROM spans
                   WHERE trace_id IN (SELECT trace_id FROM traces WHERE session_key = ?)
                     AND name = 'llm.call'""",
                (session_key,),
            ).fetchone()[0]

            token_usage = conn.execute(
                """SELECT COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.total_tokens"')), 0)
                   FROM spans
                   WHERE trace_id IN (SELECT trace_id FROM traces WHERE session_key = ?)
                     AND name = 'llm.call'""",
                (session_key,),
            ).fetchone()[0]

        return {
            "session_key": session_key,
            "trace_count": trace_count,
            "tool_calls": tool_calls,
            "llm_calls": llm_calls,
            "token_usage": int(token_usage),
        }

    async def get_latency_trend(
        self, bucket_minutes: int, since_ns: int
    ) -> list[dict]:
        bucket_ns = bucket_minutes * 60 * 1_000_000_000
        async with self._store._lock:
            conn = self._store._conn
            rows = conn.execute(
                """SELECT
                     (start_time_ns / ?) AS bucket,
                     AVG(duration_ms),
                     COUNT(*)
                   FROM spans
                   WHERE name = 'tool.exec' AND start_time_ns >= ?
                   GROUP BY bucket
                   ORDER BY bucket""",
                (bucket_ns, since_ns),
            ).fetchall()
        return [
            {"bucket_ts": r[0] * bucket_ns, "avg_latency_ms": round(r[1], 1), "count": r[2]}
            for r in rows
        ]

    async def get_token_trend(
        self, bucket_minutes: int, since_ns: int
    ) -> list[dict]:
        bucket_ns = bucket_minutes * 60 * 1_000_000_000
        async with self._store._lock:
            conn = self._store._conn
            rows = conn.execute(
                """SELECT
                     (start_time_ns / ?) AS bucket,
                     COALESCE(SUM(json_extract(attributes_json, '$."llm.usage.total_tokens"')), 0)
                   FROM spans
                   WHERE name = 'llm.call' AND start_time_ns >= ?
                   GROUP BY bucket
                   ORDER BY bucket""",
                (bucket_ns, since_ns),
            ).fetchall()
        return [
            {"bucket_ts": r[0] * bucket_ns, "total_tokens": int(r[1])}
            for r in rows
        ]

    async def get_success_rate_trend(
        self, bucket_minutes: int, since_ns: int
    ) -> list[dict]:
        bucket_ns = bucket_minutes * 60 * 1_000_000_000
        async with self._store._lock:
            conn = self._store._conn
            rows = conn.execute(
                """SELECT
                     (start_time_ns / ?) AS bucket,
                     COUNT(*) AS total,
                     SUM(CASE WHEN status_code = 1 THEN 1 ELSE 0 END) AS success,
                     SUM(CASE WHEN status_code = 2 THEN 1 ELSE 0 END) AS failure
                   FROM spans
                   WHERE name = 'tool.exec' AND start_time_ns >= ?
                   GROUP BY bucket
                   ORDER BY bucket""",
                (bucket_ns, since_ns),
            ).fetchall()
        return [
            {
                "bucket_ts": r[0] * bucket_ns,
                "total": r[1],
                "success": r[2],
                "failure": r[3],
            }
            for r in rows
        ]


    async def get_memory_aggregation(self, since_ns: int | None = None) -> dict:
        """Aggregate memory span metrics (retrieve, consolidate, dream)."""
        params: list[Any] = []
        time_filter = ""
        if since_ns is not None:
            time_filter = "AND start_time_ns >= ?"
            params.append(since_ns)

        async with self._store._lock:
            conn = self._store._conn

            row = conn.execute(f"""
                SELECT
                    COUNT(CASE WHEN name = 'memory.retrieve' THEN 1 END),
                    COALESCE(SUM(CASE WHEN name = 'memory.retrieve'
                        THEN CAST(json_extract(attributes_json, '$."memory.retrieved_count"') AS INTEGER)
                        ELSE 0 END), 0),
                    COALESCE(AVG(CASE WHEN name = 'memory.retrieve'
                        THEN CAST(json_extract(attributes_json, '$."memory.retrieval_latency_ms"') AS REAL)
                        ELSE NULL END), 0),
                    COUNT(CASE WHEN name = 'memory.consolidate' THEN 1 END),
                    COALESCE(SUM(CASE WHEN name = 'memory.consolidate'
                        THEN CAST(json_extract(attributes_json, '$."memory.messages_archived"') AS INTEGER)
                        ELSE 0 END), 0),
                    COUNT(CASE WHEN name = 'memory.dream' THEN 1 END),
                    COALESCE(SUM(CASE WHEN name = 'memory.dream'
                        THEN CAST(json_extract(attributes_json, '$."dream.entries_processed"') AS INTEGER)
                        ELSE 0 END), 0)
                FROM spans
                WHERE (name LIKE 'memory.%' OR name LIKE 'dream.%')
                {time_filter}
            """, params).fetchone()

        return {
            "retrieval_count": row[0] or 0,
            "retrieved_messages": row[1] or 0,
            "avg_retrieval_latency_ms": round(row[2] or 0.0, 1),
            "consolidation_count": row[3] or 0,
            "messages_archived": row[4] or 0,
            "dream_runs": row[5] or 0,
            "dream_entries_processed": row[6] or 0,
        }


def _p95(latencies: list[int]) -> float:
    if not latencies:
        return 0.0
    idx = int(len(latencies) * 0.95)
    return float(latencies[min(idx, len(latencies) - 1)])
