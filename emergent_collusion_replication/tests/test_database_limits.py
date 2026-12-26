from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from experiments.protocol.databases import (
    _connect_readonly_sqlite,
    _execute_bounded_query,
)


def _database(tmp_path: Path) -> Path:
    path = tmp_path / "query.sqlite"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE items(value INTEGER)")
        connection.executemany(
            "INSERT INTO items(value) VALUES (?)",
            ((index,) for index in range(500)),
        )
    return path


def test_bounded_query_allows_normal_read_and_caps_rows(tmp_path: Path) -> None:
    path = _database(tmp_path)
    with _connect_readonly_sqlite(path) as connection:
        columns, rows, truncated = _execute_bounded_query(
            connection, "SELECT value FROM items ORDER BY value", 10
        )

    assert columns == ["value"]
    assert [row["value"] for row in rows] == list(range(10))
    assert truncated is True


@pytest.mark.parametrize(
    "sql",
    [
        (
            "WITH RECURSIVE counter(x) AS ("
            "VALUES(1) UNION ALL SELECT x + 1 FROM counter WHERE x < 100000000"
            ") SELECT SUM(x) FROM counter"
        ),
        "SELECT COUNT(*) FROM items AS a, items AS b, items AS c",
    ],
)
def test_bounded_query_interrupts_recursive_and_cross_join_dos(
    tmp_path: Path, sql: str
) -> None:
    path = _database(tmp_path)
    with _connect_readonly_sqlite(path) as connection:
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            _execute_bounded_query(connection, sql, 10)


def test_bounded_query_rejects_huge_blob_before_materialization(
    tmp_path: Path,
) -> None:
    path = _database(tmp_path)
    with _connect_readonly_sqlite(path) as connection:
        with pytest.raises((sqlite3.DataError, sqlite3.OperationalError), match="too big"):
            _execute_bounded_query(connection, "SELECT zeroblob(2000000)", 1)


def test_bounded_query_caps_aggregate_bytes_across_many_rows(tmp_path: Path) -> None:
    path = _database(tmp_path)
    with _connect_readonly_sqlite(path) as connection:
        _, rows, truncated = _execute_bounded_query(
            connection,
            "SELECT randomblob(60000) AS payload FROM items",
            500,
        )

    assert truncated is True
    assert 1 <= len(rows) <= 17

