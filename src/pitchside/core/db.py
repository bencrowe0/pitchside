"""DuckDB access: one in-memory database per source holding its views, and thread-safe query helpers.

Streamlit serves each browser session on its own thread, and a DuckDB connection isn't safe to share across threads,
so every query runs on a fresh `cursor()` of the shared connection (cheap: same database, same views).
"""
from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any

import duckdb
import pandas as pd

from .sources import Source


class Database:
    def __init__(self, source: Source, threads: int | None = None):
        self.source = source
        self.con = duckdb.connect(":memory:")
        if threads:
            self.con.execute(f"SET threads = {int(threads)}")
        self._lock = threading.Lock()
        with self._lock:
            source.register(self.con)

    def cursor(self) -> duckdb.DuckDBPyConnection:
        with self._lock:
            return self.con.cursor()

    def df(self, sql: str, params: Sequence[Any] | None = None) -> pd.DataFrame:
        cur = self.cursor()
        try:
            return cur.execute(sql, list(params or [])).df()
        finally:
            cur.close()

    def scalar(self, sql: str, params: Sequence[Any] | None = None) -> Any:
        cur = self.cursor()
        try:
            row = cur.execute(sql, list(params or [])).fetchone()
            return row[0] if row else None
        finally:
            cur.close()

    def columns(self, view: str) -> pd.DataFrame:
        """Column names and DuckDB types of a view."""
        return self.df(f"DESCRIBE SELECT * FROM {quote(view)}")[["column_name", "column_type"]]

    def has_view(self, view: str) -> bool:
        return bool(self.scalar("SELECT count(*) FROM duckdb_views() WHERE view_name = ?", [view]))


def quote(name: str) -> str:
    """Quote an identifier for SQL."""
    return '"' + str(name).replace('"', '""') + '"'
