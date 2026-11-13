"""Column profiles: type, completeness, distinct values, range, for any view, plus completeness by group.

Uses DuckDB's SUMMARIZE (one pass, approximate distinct counts), so profiling ~19 M rows takes seconds. Results are
small tables: callers cache them (on disk for unfiltered profiles, in memory for filtered ones).
"""
from __future__ import annotations

import pandas as pd

from .db import Database, quote
from .filters import Where


def profile(db: Database, view: str, where: Where | None = None) -> pd.DataFrame:
    where = where or Where()
    sql = f"SUMMARIZE SELECT * FROM {quote(view)} {where.sql()}"
    s = db.df(sql, where.params)
    out = pd.DataFrame({
        "column": s.column_name,
        "type": s.column_type,
        "rows": s["count"],
        "filled_pct": (100 - s.null_percentage.astype(float)).round(2),
        "distinct_approx": s.approx_unique,
        "min": s["min"],
        "max": s["max"],
        "mean": pd.to_numeric(s["avg"], errors="coerce").round(3),
    })
    return out


def completeness_by(db: Database, view: str, group: str, where: Where | None = None,
                    max_groups: int = 40) -> pd.DataFrame:
    """Share of non-null values (%) for every column, by each value of `group` (columns × groups). For data where
    most columns apply only to some rows (event types), this shows what's missing by design."""
    where = where or Where()
    cols = db.columns(view).column_name.tolist()
    g = quote(group)
    parts = ", ".join(f"round(100.0 * count({quote(c)}) / count(*), 1) AS {quote(c)}" for c in cols if c != group)
    sql = (f"SELECT {g} AS __group, count(*) AS __rows, {parts} FROM {quote(view)} {where.sql()} "
           f"GROUP BY {g} ORDER BY __rows DESC LIMIT {int(max_groups)}")
    wide = db.df(sql, where.params)
    wide["__group"] = [("(none)" if g is None or g != g else str(g)) for g in wide["__group"]]  # NULL group -> label
    table = wide.set_index("__group").drop(columns="__rows").T
    table.columns.name = group
    table.loc["(rows)"] = wide.set_index("__group")["__rows"]
    return table
