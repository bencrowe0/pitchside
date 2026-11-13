"""Read-only guard for user-written SQL: one SELECT-style statement, nothing that writes, attaches, loads
extensions or changes settings. Words inside string literals and quoted names are ignored."""
from __future__ import annotations

import re

ALLOWED = ("select", "with", "describe", "summarize", "show", "explain", "from", "pivot", "unpivot", "values")


def check(sql: str) -> str | None:
    """Reason the statement isn't allowed, or None."""
    body = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S).strip().rstrip(";").strip()
    if not body:
        return "Write a query first."
    if ";" in body:
        return "One statement at a time."
    if body.split(None, 1)[0].lower() not in ALLOWED:
        return "Only read-only statements: " + ", ".join(a.upper() for a in ALLOWED) + "."
    bare = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", "''", body)  # ignore words inside strings and names
    if re.search(r"\b(copy|attach|detach|install|load|export|import|create|insert|update|delete|drop|alter|set|"
                 r"pragma|call)\b", bare, re.I):
        return "Statements that write, attach or change settings aren't allowed here."
    return None
