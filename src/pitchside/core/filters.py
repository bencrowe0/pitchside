"""Turn filter choices into a SQL WHERE clause with parameters, for any view.

A filter only applies to a view that has its column, so the same sidebar choices work across tables with different
columns. Numeric ranges keep NULLs unless asked not to (a missing value isn't outside the range, it's unknown).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .db import quote


@dataclass
class Filter:
    column: str
    kind: str                    # "in" | "range" | "contains" | "eq"
    value: Any = None
    keep_nulls: bool = True


@dataclass
class Where:
    clauses: list[str] = field(default_factory=list)
    params: list[Any] = field(default_factory=list)

    def sql(self) -> str:
        return ("WHERE " + " AND ".join(self.clauses)) if self.clauses else ""


def build_where(filters: list[Filter], columns: set[str]) -> Where:
    """SQL for the filters whose column the view has; the rest are skipped."""
    w = Where()
    for f in filters:
        if f.column not in columns or f.value is None:
            continue
        c = quote(f.column)
        if f.kind == "in":
            values = list(f.value)
            if not values:
                continue
            w.clauses.append(f"list_contains(?, {c})")
            w.params.append(values)
        elif f.kind == "eq":
            w.clauses.append(f"{c} = ?")
            w.params.append(f.value)
        elif f.kind == "range":
            lo, hi = f.value
            cond = f"({c} BETWEEN ? AND ?)"
            w.clauses.append(f"({cond} OR {c} IS NULL)" if f.keep_nulls else cond)
            w.params += [lo, hi]
        elif f.kind == "contains":
            w.clauses.append(f"contains(lower(CAST({c} AS VARCHAR)), lower(?))")
            w.params.append(str(f.value))
        else:
            raise ValueError(f"unknown filter kind {f.kind!r}")
    return w
