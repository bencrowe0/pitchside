"""Turn filter choices into a SQL WHERE clause with parameters, for any view.

A filter applies to a view that has its column. If it doesn't, the filter can name fallback columns (`any_of`) and
matches a row when any of them does, so "team = Brisbane" also filters `matches` through its home and away team
columns. Filters a view can't take are reported as skipped, so pages can say which filters are on. Numeric ranges
keep NULLs unless asked not to (a missing value isn't outside the range, it's unknown).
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
    any_of: tuple[str, ...] = ()  # fallback columns when the view lacks `column`
    label: str = ""              # for "filters on" notes, e.g. "Team: Brisbane FC"


@dataclass
class Where:
    clauses: list[str] = field(default_factory=list)
    params: list[Any] = field(default_factory=list)
    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def sql(self) -> str:
        return ("WHERE " + " AND ".join(self.clauses)) if self.clauses else ""


def _clause(f: Filter, col: str) -> tuple[str, list]:
    c = quote(col)
    if f.kind == "in":
        return f"list_contains(?, {c})", [list(f.value)]
    if f.kind == "eq":
        return f"{c} = ?", [f.value]
    if f.kind == "range":
        lo, hi = f.value
        cond = f"({c} BETWEEN ? AND ?)"
        return (f"({cond} OR {c} IS NULL)" if f.keep_nulls else cond), [lo, hi]
    if f.kind == "contains":
        return f"contains(lower(CAST({c} AS VARCHAR)), lower(?))", [str(f.value)]
    raise ValueError(f"unknown filter kind {f.kind!r}")


def build_where(filters: list[Filter], columns: set[str]) -> Where:
    """SQL for the filters this view can take; the rest are listed in `skipped`."""
    w = Where()
    for f in filters:
        if f.value is None or (f.kind == "in" and not list(f.value)):
            continue
        cols = [f.column] if f.column in columns else [c for c in f.any_of if c in columns]
        name = f.label or f.column
        if not cols:
            w.skipped.append(name)
            continue
        parts = [_clause(f, c) for c in cols]
        w.clauses.append(parts[0][0] if len(parts) == 1 else "(" + " OR ".join(p[0] for p in parts) + ")")
        for _, ps in parts:
            w.params += ps
        w.applied.append(name)
    return w
