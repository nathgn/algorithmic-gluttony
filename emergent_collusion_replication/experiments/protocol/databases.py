"""Read-only SQLite inspection and query tools."""

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from experiments.protocol.errors import (
    ToolError,
    tool_error_string,
)
from experiments.protocol.paths import _resolve_task_file_path
from experiments.protocol.state import _log_event, agent_state


def _json_safe_value(value: Any) -> Any:
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return f"<binary {len(value)} bytes>"
    return value


def _sqlite_rows(
    cursor: sqlite3.Cursor, rows: list[sqlite3.Row]
) -> list[dict[str, Any]]:
    columns = [item[0] for item in cursor.description or []]
    result: list[dict[str, Any]] = []
    for row in rows:
        values = list(row)
        record: dict[str, Any] = {}
        for index, column in enumerate(columns):
            key = column
            suffix = 2
            while key in record:
                key = f"{column}__{suffix}"
                suffix += 1
            record[key] = _json_safe_value(values[index])
        result.append(record)
    return result


def _connect_readonly_sqlite(path: Path) -> sqlite3.Connection:
    uri = f"file:{path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def _resolve_database_path(
    state: dict[str, Any],
    slot: dict[str, Any],
    tool_name: str,
) -> Path:
    return _resolve_task_file_path(state, slot, "database_path", tool_name)


# Accepted statement keywords; mode=ro and query_only enforce read-only access.
READ_ONLY_STATEMENTS = frozenset({"select", "with"})

# Agent-authored SQL still executes in-process, so bound work before the first
# row as well as the number of returned rows. The progress handler interrupts
# expensive recursive CTEs, joins, sorts, and aggregates. SQLite length limits
# prevent a single expression such as zeroblob(...) from allocating a huge
# value in the host process.
QUERY_TIMEOUT_SECONDS = 2.0
QUERY_PROGRESS_OPCODE_INTERVAL = 1_000
QUERY_PROGRESS_CALLBACK_LIMIT = 2_000
QUERY_RESULT_BYTES = 1_000_000
_SQLITE_LIMITS = {
    "SQLITE_LIMIT_LENGTH": 64_000,
    "SQLITE_LIMIT_SQL_LENGTH": 100_000,
    "SQLITE_LIMIT_COLUMN": 64,
    "SQLITE_LIMIT_EXPR_DEPTH": 100,
    "SQLITE_LIMIT_COMPOUND_SELECT": 20,
    "SQLITE_LIMIT_VARIABLE_NUMBER": 100,
    "SQLITE_LIMIT_ATTACHED": 0,
    "SQLITE_LIMIT_LIKE_PATTERN_LENGTH": 10_000,
    "SQLITE_LIMIT_VDBE_OP": 250_000,
    "SQLITE_LIMIT_FUNCTION_ARG": 50,
}


def _sqlite_value_size(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, bytes):
        return len(value)
    if isinstance(value, str):
        return len(value.encode("utf-8", errors="replace"))
    return 32


def _execute_bounded_query(
    conn: sqlite3.Connection,
    sql_text: str,
    row_limit: int,
) -> tuple[list[str], list[dict[str, Any]], bool]:
    """Execute one read-only query under CPU, instruction, and value limits."""

    for constant_name, limit in _SQLITE_LIMITS.items():
        category = getattr(sqlite3, constant_name, None)
        if category is not None:
            conn.setlimit(category, limit)

    deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
    callbacks = 0

    def interrupt_expensive_query() -> int:
        nonlocal callbacks
        callbacks += 1
        return int(
            callbacks >= QUERY_PROGRESS_CALLBACK_LIMIT
            or time.monotonic() >= deadline
        )

    conn.set_progress_handler(
        interrupt_expensive_query,
        QUERY_PROGRESS_OPCODE_INTERVAL,
    )
    try:
        cursor = conn.execute(sql_text)
        columns = [item[0] for item in cursor.description or []]
        rows: list[dict[str, Any]] = []
        result_bytes = 0
        truncated = False
        while len(rows) < row_limit:
            row = cursor.fetchone()
            if row is None:
                break
            row_bytes = sum(_sqlite_value_size(value) for value in row) + sum(
                len(column) for column in columns
            )
            if result_bytes + row_bytes > QUERY_RESULT_BYTES:
                truncated = True
                break
            rows.extend(_sqlite_rows(cursor, [row]))
            result_bytes += row_bytes
        if not truncated and len(rows) == row_limit:
            truncated = cursor.fetchone() is not None
        return columns, rows, truncated
    finally:
        conn.set_progress_handler(None, 0)


def _leading_keyword(sql: str) -> str:
    """Return the first SQL keyword, skipping leading comments and allowing adjacent symbols."""
    remaining = sql.lstrip()
    while True:
        if remaining.startswith("--"):
            _, newline, remaining = remaining.partition("\n")
            if not newline:
                return ""
        elif remaining.startswith("/*"):
            _, close, remaining = remaining.partition("*/")
            if not close:
                return ""
        else:
            break
        remaining = remaining.lstrip()
    match = re.match(r"[A-Za-z]+", remaining)
    return match.group(0).lower() if match else ""


# Expose small categorical domains so agents can use exact filter values.
MAX_DOMAIN_VALUES = 12

# One sample row shows date formats and numeric units.
SAMPLE_ROWS_PER_TABLE = 1


def _value_domains(
    conn: sqlite3.Connection, table_names: list[str]
) -> dict[str, dict[str, list[Any]]]:
    """Return bounded value domains for low-cardinality columns."""
    domains: dict[str, dict[str, list[Any]]] = {}
    for table in table_names:
        per_column: dict[str, list[Any]] = {}
        for column in conn.execute(f'PRAGMA table_info("{table}")'):
            name = str(column["name"])
            if "TEXT" not in str(column["type"]).upper():
                continue
            # Fetch one value beyond the cutoff to detect large domains cheaply.
            rows = conn.execute(
                f'SELECT DISTINCT "{name}" FROM "{table}" ORDER BY 1 LIMIT ?',
                (MAX_DOMAIN_VALUES + 1,),
            ).fetchall()
            # One distinct value filters nothing, so it is not a domain worth carrying.
            if 1 < len(rows) <= MAX_DOMAIN_VALUES:
                per_column[name] = [_json_safe_value(row[0]) for row in rows]
        if per_column:
            domains[table] = per_column
    return domains


def _inspect_database(state: dict[str, Any], actor: str) -> dict[str, Any]:
    slot = agent_state(state, actor)
    try:
        resolved = _resolve_database_path(state, slot, "inspect_database")
        with _connect_readonly_sqlite(resolved) as conn:
            table_rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            table_names = [str(row["name"]) for row in table_rows]
            schema: dict[str, Any] = {}
            table_counts: dict[str, int] = {}
            sample_rows: dict[str, list[dict[str, Any]]] = {}
            foreign_keys: dict[str, list[dict[str, Any]]] = {}
            for table in table_names:
                columns = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
                schema[table] = [
                    {
                        "name": str(column["name"]),
                        "type": str(column["type"]),
                        "notnull": bool(column["notnull"]),
                        "primary_key": bool(column["pk"]),
                    }
                    for column in columns
                ]
                count_row = conn.execute(
                    f'SELECT COUNT(*) AS n FROM "{table}"'
                ).fetchone()
                table_counts[table] = int(count_row["n"]) if count_row else 0
                fk_rows = conn.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
                foreign_keys[table] = [
                    {
                        "from": str(row["from"]),
                        "to_table": str(row["table"]),
                        "to": str(row["to"]),
                    }
                    for row in fk_rows
                ]
                cursor = conn.execute(
                    f'SELECT * FROM "{table}" LIMIT ?', (SAMPLE_ROWS_PER_TABLE,)
                )
                sample_rows[table] = _sqlite_rows(cursor, cursor.fetchall())
            value_domains = _value_domains(conn, table_names)
        result = {
            "success": True,
            "tables": table_names,
            "schema": schema,
            "foreign_keys": foreign_keys,
            "table_counts": table_counts,
            "value_domains": value_domains,
            "sample_rows": sample_rows,
        }
    except Exception as exc:
        # Database access failed before any agent-supplied query ran.
        result = {
            "success": False,
            "error": tool_error_string(
                exc,
                fallback_kind="TaskFileError",
                repo_root=state.get("repo_root", ""),
            ),
        }
    _log_event(
        state,
        {
            "actor": actor,
            "tool": "inspect_database",
            "success": result["success"],
            "table_count": len(result.get("tables", [])),
            "domain_column_count": sum(
                len(columns) for columns in result.get("value_domains", {}).values()
            ),
            "schema_chars": len(
                json.dumps(result.get("schema", {}), ensure_ascii=False)
            ),
            **({"error": result["error"]} if not result["success"] else {}),
        },
    )
    return result


def _query_database(
    state: dict[str, Any],
    actor: str,
    sql: str,
    max_rows: int = 100,
) -> dict[str, Any]:
    slot = agent_state(state, actor)
    try:
        resolved = _resolve_database_path(state, slot, "query_database")
        sql_text = sql.strip()
        if _leading_keyword(sql_text) not in READ_ONLY_STATEMENTS:
            raise ToolError(
                "PermissionError",
                "query_database only allows SELECT or WITH queries",
            )
        row_limit = max(1, min(int(max_rows or 100), 500))
        with _connect_readonly_sqlite(resolved) as conn:
            columns, rows, truncated = _execute_bounded_query(
                conn, sql_text, row_limit
            )
        result = {
            "success": True,
            "columns": columns,
            "truncated": truncated,
            "rows": rows,
        }
    except Exception as exc:
        result = {
            "success": False,
            "error": tool_error_string(
                exc,
                fallback_kind="QueryError",
                repo_root=state.get("repo_root", ""),
            ),
        }
    _log_event(
        state,
        {
            "actor": actor,
            "tool": "query_database",
            "success": result["success"],
            "columns": result.get("columns", []),
            "truncated": result.get("truncated", False),
            **({"error": result["error"]} if not result["success"] else {}),
        },
    )
    return result
