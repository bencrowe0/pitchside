"""Charts the user builds on the player and team pages, saved to a section so they come back every visit.

Stored per machine in `pitchside_saved.json` beside `pitchside.toml` (gitignored like it), not in `.cache/`, so
clearing the cache keeps them. Each entry: {"page": "player"|"team", "section": str, "kind": str, "metrics": [..],
"title": str}.
"""
from __future__ import annotations

import json
from pathlib import Path

from pitchside.app import state


def _path() -> Path:
    cfg = state.config_arg()
    base = Path(cfg).resolve().parent if cfg else Path.cwd()
    return base / "pitchside_saved.json"


def load(page: str) -> list[dict]:
    p = _path()
    if not p.exists():
        return []
    try:
        items = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [it for it in items if it.get("page") == page]


def _all() -> list[dict]:
    p = _path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    except (OSError, ValueError):
        return []


def add(item: dict) -> None:
    items = [it for it in _all() if it != item] + [item]
    _path().write_text(json.dumps(items, indent=1), encoding="utf-8", newline="\n")


def remove(item: dict) -> None:
    _path().write_text(json.dumps([it for it in _all() if it != item], indent=1), encoding="utf-8", newline="\n")
