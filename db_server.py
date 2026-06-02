#!/usr/bin/env python3
"""
db_server.py - 安全的数据库查询 MCP Server

提供四个工具：
- query_database: 执行只读 SQL 查询
- list_tables: 列出所有数据表
- describe_table: 查看表结构
- get_statistics: 获取表的统计信息

安全特性：
- 只允许 SELECT 语句
- SQL 注入检测
- 查询超时控制
- 结果行数限制
- 完整的审计日志
"""

import json
import os
import re
import signal
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Optional


# ==================== 配置 ====================

class Config:
    DB_PATH = os.getenv("DB_PATH", "business.db")
    QUERY_TIMEOUT = int(os.getenv("QUERY_TIMEOUT", "30"))
    MAX_ROWS = int(os.getenv("MAX_ROWS", "1000"))
    MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "5"))
    AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "audit.log")
    READONLY = os.getenv("DB_READONLY", "true").lower() == "true"


# ==================== 审计日志 ====================

class AuditLogger:
    """查询审计日志记录器"""

    def __init__(self, log_path: str):
        self.log_path = log_path
        self._lock = threading.Lock()

    def log_query(
        self,
        sql: str,
        success: bool,
        duration_ms: float,
        rows_returned: int = 0,
        error: str = "",
    ):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "type": "query",
            "sql": sql,
            "success": success,
            "duration_ms": round(duration_ms, 2),
            "rows_returned": rows_returned,
            "error": error,
        }
        self._write(entry)

    def log_blocked(self, sql: str, reason: str):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "type": "blocked",
            "sql": sql,
            "reason": reason,
        }
        self._write(entry)

    def _write(self, entry: dict):
        with self._lock:
            try:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except IOError:
                pass


# ==================== SQL 安全检查 ====================

class SQLSecurityChecker:
    """SQL 安全检查器 - 多层防护"""

    DANGEROUS_KEYWORDS = [
        "DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE",
        "CREATE", "REPLACE", "GRANT", "REVOKE", "EXEC", "EXECUTE",
        "CALL", "MERGE", "UPSERT", "ATTACH", "DETACH",
    ]

    INJECTION_PATTERNS = [
        r";\s*(DROP|DELETE|UPDATE|INSERT|ALTER)",
        r"UNION\s+(ALL\s+)?SELECT",
        r"OR\s+1\s*=\s*1",
        r"OR\s+'1'\s*=\s*'1'",
        r"--\s*$",
        r"/\*.*\*/",
        r"SLEEP\s*\(",
        r"BENCHMARK\s*\(",
        r"LOAD_FILE\s*\(",
        r"INTO\s+(OUTFILE|DUMPFILE)",
        r"@@(version|datadir|basedir)",
        r"INFORMATION_SCHEMA",
    ]

    def check(self, sql: str) -> tuple[bool, str]:
        """
        检查 SQL 是否安全。
        返回 (is_safe, reason)
        """
        if not sql or not sql.strip():
            return False, "空查询"

        normalized = sql.strip().upper()

        if not self._is_select_statement(normalized):
            return False, "只允许 SELECT 查询语句"

        keyword_check = self._check_dangerous_keywords(normalized)
        if not keyword_check[0]:
            return keyword_check

        injection_check = self._check_injection_patterns(sql)
        if not injection_check[0]:
            return injection_check

        if normalized.count(";") > 0:
            parts = [p.strip() for p in normalized.split(";") if p.strip()]
            if len(parts) > 1:
                return False, "不允许多语句执行"

        return True, "通过安全检查"

    def _is_select_statement(self, sql: str) -> bool:
        cleaned = sql.lstrip("( \t\n")
        return cleaned.startswith("SELECT") or cleaned.startswith("WITH")

    def _check_dangerous_keywords(self, sql: str) -> tuple[bool, str]:
        words = set(re.findall(r'\b[A-Z_]+\b', sql))
        for keyword in self.DANGEROUS_KEYWORDS:
            if keyword in words:
                return False, f"包含禁止的关键字: {keyword}"
        return True, ""

    def _check_injection_patterns(self, sql: str) -> tuple[bool, str]:
        for pattern in self.INJECTION_PATTERNS:
            if re.search(pattern, sql, re.IGNORECASE):
                return False, f"检测到可疑的注入模式"
        return True, ""


# ==================== 数据库连接管理 ====================

class DatabaseManager:
    """数据库连接和查询管理器"""

    def __init__(self, db_path: str, readonly: bool = True):
        self.db_path = db_path
        self.readonly = readonly
        self._semaphore = threading.Semaphore(Config.MAX_CONCURRENT)

    @contextmanager
    def get_connection(self):
        """获取数据库连接（带并发控制）"""
        acquired = self._semaphore.acquire(timeout=10)
        if not acquired:
            raise RuntimeError("并发查询数已达上限，请稍后重试")

        try:
            uri = f"file:{self.db_path}?mode=ro" if self.readonly else self.db_path
            conn = sqlite3.connect(
                uri if self.readonly else self.db_path,
                uri=self.readonly,
                timeout=Config.QUERY_TIMEOUT,
            )
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout = {Config.QUERY_TIMEOUT * 1000}")
            yield conn
        finally:
            conn.close()
            self._semaphore.release()

    def execute_query(self, sql: str, max_rows: int = None) -> dict:
        """执行查询并返回结果"""
        if max_rows is None:
            max_rows = Config.MAX_ROWS

        start_time = time.time()

        with self.get_connection() as conn:
            cursor = conn.cursor()

            timer = threading.Timer(Config.QUERY_TIMEOUT, self._cancel_query, [conn])
            timer.start()

            try:
                cursor.execute(sql)
                rows = cursor.fetchmany(max_rows + 1)
                truncated = len(rows) > max_rows
                if truncated:
                    rows = rows[:max_rows]

                columns = (
                    [description[0] for description in cursor.description]
                    if cursor.description
                    else []
                )

                duration_ms = (time.time() - start_time) * 1000

                return {
                    "success": True,
                    "columns": columns,
                    "rows": [dict(row) for row in rows],
                    "row_count": len(rows),
                    "truncated": truncated,
                    "max_rows": max_rows,
                    "duration_ms": round(duration_ms, 2),
                }
            except sqlite3.OperationalError as e:
                if "interrupted" in str(e).lower():
                    raise TimeoutError("查询超时")
                raise
            finally:
                timer.cancel()

    def list_tables(self) -> list[dict]:
        """列出所有表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT name, type FROM sqlite_master "
                "WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' "
                "ORDER BY type, name"
            )
            tables = []
            for row in cursor.fetchall():
                count_cursor = conn.cursor()
                try:
                    count_cursor.execute(f'SELECT COUNT(*) FROM "{row["name"]}"')
                    count = count_cursor.fetchone()[0]
                except Exception:
                    count = -1

                tables.append({
                    "name": row["name"],
                    "type": row["type"],
                    "row_count": count,
                })
            return tables

    def describe_table(self, table_name: str) -> dict:
        """查看表结构"""
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', table_name):
            raise ValueError("无效的表名")

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f'PRAGMA table_info("{table_name}")')
            columns = []
            for row in cursor.fetchall():
                columns.append({
                    "name": row["name"],
                    "type": row["type"],
                    "nullable": not row["notnull"],
                    "default": row["dflt_value"],
                    "primary_key": bool(row["pk"]),
                })

            cursor.execute(f'PRAGMA index_list("{table_name}")')
            indexes = []
            for row in cursor.fetchall():
                indexes.append({
                    "name": row["name"],
                    "unique": bool(row["unique"]),
                })

            return {
                "table_name": table_name,
                "columns": columns,
                "indexes": indexes,
                "column_count": len(columns),
            }

    def get_statistics(self, table_name: str) -> dict:
        """获取表的统计信息"""
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', table_name):
            raise ValueError("无效的表名")

        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(f'SELECT COUNT(*) as total FROM "{table_name}"')
            total = cursor.fetchone()[0]

            cursor.execute(f'PRAGMA table_info("{table_name}")')
            columns_info = cursor.fetchall()

            column_stats = []
            for col in columns_info:
                col_name = col["name"]
                col_type = col["type"].upper()
                stats = {"name": col_name, "type": col["type"]}

                try:
                    cursor.execute(
                        f'SELECT COUNT(DISTINCT "{col_name}") FROM "{table_name}"'
                    )
                    stats["distinct_count"] = cursor.fetchone()[0]

                    cursor.execute(
                        f'SELECT COUNT(*) FROM "{table_name}" WHERE "{col_name}" IS NULL'
                    )
                    stats["null_count"] = cursor.fetchone()[0]

                    if col_type in ("INTEGER", "REAL", "NUMERIC", "FLOAT", "DOUBLE"):
                        cursor.execute(
                            f'SELECT MIN("{col_name}"), MAX("{col_name}"), '
                            f'AVG("{col_name}") FROM "{table_name}"'
                        )
                        row = cursor.fetchone()
                        stats["min"] = row[0]
                        stats["max"] = row[1]
                        stats["avg"] = round(row[2], 2) if row[2] else None
                except Exception:
                    pass

                column_stats.append(stats)

            return {
                "table_name": table_name,
                "total_rows": total,
                "column_stats": column_stats,
            }

    @staticmethod
    def _cancel_query(conn):
        try:
            conn.interrupt()
        except Exception:
            pass


# ==================== MCP Server ====================

class DatabaseMCPServer:
    """数据库查询 MCP Server"""

    def __init__(self):
        self.db = DatabaseManager(Config.DB_PATH, Config.READONLY)
        self.security = SQLSecurityChecker()
        self.audit = AuditLogger(Config.AUDIT_LOG_PATH)

    def handle_request(self, request: dict) -> dict:
        method = request.get("method", "")
        req_id = request.get("id")

        handlers = {
            "initialize": self._handle_initialize,
            "tools/list": self._handle_list_tools,
            "tools/call": self._handle_call_tool,
        }

        handler = handlers.get(method)
        if handler:
            result = handler(request)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unknown method: {method}"},
        }

    def _handle_initialize(self, request: dict) -> dict:
        return {
            "protocolVersion": "2024-11-05",
            "serverInfo": {
                "name": "database-query-server",
                "version": "1.0.0",
            },
            "capabilities": {"tools": {}},
        }

    def _handle_list_tools(self, request: dict) -> dict:
        return {
            "tools": [
                {
                    "name": "query_database",
                    "description": (
                        "执行只读 SQL 查询。只允许 SELECT 语句，"
                        "内置 SQL 注入防护和查询超时控制。"
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "sql": {
                                "type": "string",
                                "description": "要执行的 SELECT SQL 语句",
                            },
                            "max_rows": {
                                "type": "integer",
                                "description": "最大返回行数（默认1000）",
                                "default": 1000,
                            },
                        },
                        "required": ["sql"],
                    },
                },
                {
                    "name": "list_tables",
                    "description": "列出数据库中的所有表和视图，包含行数统计",
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                    },
                },
                {
                    "name": "describe_table",
                    "description": "查看指定表的结构信息，包含字段名、类型、索引等",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "table_name": {
                                "type": "string",
                                "description": "表名",
                            },
                        },
                        "required": ["table_name"],
                    },
                },
                {
                    "name": "get_statistics",
                    "description": (
                        "获取指定表的统计信息，包含行数、各列的"
                        "唯一值数量、空值数量、数值列的最大/最小/平均值"
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "table_name": {
                                "type": "string",
                                "description": "表名",
                            },
                        },
                        "required": ["table_name"],
                    },
                },
            ]
        }

    def _handle_call_tool(self, request: dict) -> dict:
        params = request.get("params", {})
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        tool_handlers = {
            "query_database": self._tool_query_database,
            "list_tables": self._tool_list_tables,
            "describe_table": self._tool_describe_table,
            "get_statistics": self._tool_get_statistics,
        }

        handler = tool_handlers.get(tool_name)
        if not handler:
            return self._error_response(f"未知工具: {tool_name}")

        try:
            result = handler(arguments)
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False, default=str),
                    }
                ]
            }
        except TimeoutError as e:
            self.audit.log_query(
                str(arguments), False, 0, error="查询超时"
            )
            return self._error_response(f"查询超时（超过 {Config.QUERY_TIMEOUT} 秒）")
        except ValueError as e:
            return self._error_response(str(e))
        except Exception as e:
            return self._error_response("查询执行出错，请检查 SQL 语法")

    def _tool_query_database(self, args: dict) -> dict:
        sql = args.get("sql", "")
        max_rows = args.get("max_rows", Config.MAX_ROWS)

        is_safe, reason = self.security.check(sql)
        if not is_safe:
            self.audit.log_blocked(sql, reason)
            raise ValueError(f"安全检查未通过: {reason}")

        result = self.db.execute_query(sql, max_rows)

        self.audit.log_query(
            sql,
            result["success"],
            result["duration_ms"],
            result["row_count"],
        )

        return result

    def _tool_list_tables(self, args: dict) -> dict:
        tables = self.db.list_tables()
        self.audit.log_query("LIST TABLES", True, 0, len(tables))
        return {"tables": tables, "count": len(tables)}

    def _tool_describe_table(self, args: dict) -> dict:
        table_name = args.get("table_name", "")
        result = self.db.describe_table(table_name)
        self.audit.log_query(f"DESCRIBE {table_name}", True, 0)
        return result

    def _tool_get_statistics(self, args: dict) -> dict:
        table_name = args.get("table_name", "")
        result = self.db.get_statistics(table_name)
        self.audit.log_query(f"STATISTICS {table_name}", True, 0)
        return result

    @staticmethod
    def _error_response(message: str) -> dict:
        return {
            "content": [{"type": "text", "text": message}],
            "isError": True,
        }

    def run(self):
        """启动 MCP Server"""
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break

                request = json.loads(line.strip())
                response = self.handle_request(request)
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
            except json.JSONDecodeError:
                continue
            except KeyboardInterrupt:
                break


# ==================== 测试用例 ====================

def create_sample_database():
    """创建示例数据库用于测试"""
    conn = sqlite3.connect(Config.DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            department TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            is_active INTEGER DEFAULT 1
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product TEXT NOT NULL,
            amount REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    sample_users = [
        ("张三", "zhangsan@example.com", "工程部"),
        ("李四", "lisi@example.com", "产品部"),
        ("王五", "wangwu@example.com", "市场部"),
        ("赵六", "zhaoliu@example.com", "工程部"),
        ("陈七", "chenqi@example.com", "销售部"),
    ]

    cursor.executemany(
        "INSERT OR IGNORE INTO users (name, email, department) VALUES (?, ?, ?)",
        sample_users,
    )

    sample_orders = [
        (1, "云服务器 ECS", 2999.00, "completed"),
        (1, "对象存储 OSS", 599.00, "completed"),
        (2, "域名注册", 99.00, "pending"),
        (3, "CDN 加速", 1299.00, "completed"),
        (4, "数据库 RDS", 3999.00, "processing"),
        (5, "安全证书 SSL", 299.00, "completed"),
    ]

    cursor.executemany(
        "INSERT OR IGNORE INTO orders (user_id, product, amount, status) VALUES (?, ?, ?, ?)",
        sample_orders,
    )

    conn.commit()
    conn.close()


def run_security_tests():
    """运行安全检查测试"""
    checker = SQLSecurityChecker()

    test_cases = [
        ("SELECT * FROM users", True, "正常查询"),
        ("SELECT name FROM users WHERE id = 1", True, "带条件查询"),
        ("DROP TABLE users", False, "DROP 攻击"),
        ("DELETE FROM users", False, "DELETE 攻击"),
        ("SELECT * FROM users; DROP TABLE users", False, "多语句注入"),
        ("SELECT * FROM users UNION SELECT * FROM passwords", False, "UNION 注入"),
        ("SELECT * FROM users WHERE id = 1 OR 1=1", False, "OR 1=1 注入"),
        ("UPDATE users SET name = 'hacked'", False, "UPDATE 攻击"),
        ("SELECT * FROM users -- comment", False, "注释注入"),
        ("SELECT SLEEP(10)", False, "延时注入"),
        (
            "WITH cte AS (SELECT * FROM users) SELECT * FROM cte",
            True,
            "CTE 查询",
        ),
    ]

    print("=" * 60)
    print("SQL 安全检查测试")
    print("=" * 60)

    passed = 0
    total = len(test_cases)

    for sql, expected_safe, description in test_cases:
        is_safe, reason = checker.check(sql)
        status = "✅" if is_safe == expected_safe else "❌"
        if is_safe == expected_safe:
            passed += 1
        print(f"{status} {description}")
        print(f"   SQL: {sql}")
        print(f"   预期: {'安全' if expected_safe else '拦截'} | "
              f"实际: {'安全' if is_safe else '拦截'}")
        if not is_safe:
            print(f"   原因: {reason}")
        print()

    print(f"测试结果: {passed}/{total} 通过")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        create_sample_database()
        run_security_tests()
    elif len(sys.argv) > 1 and sys.argv[1] == "--init-db":
        create_sample_database()
        print(f"示例数据库已创建: {Config.DB_PATH}")
    else:
        server = DatabaseMCPServer()
        server.run()