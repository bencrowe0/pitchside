"""Things the user saves, so they come back every visit: charts built on the player and team pages, and moments
saved in Playback (PLAN.md phase 4).

Stored per machine in `pitchside_saved.json` beside `pitchside.toml` (gitignored like it), not in `.cache/`, so
clearing the cache keeps them. A chart: {"page": "player"|"team", "section": str, "kind": str, "metrics": [..],
"title": str}. A moment: {"page": "moments", "id", "source", "match", "period", "frame", "opts" (the player's
options, `player.clean_opts`), "selected" (the clicked player or None), "note", "title", "created"}.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime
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


def _write(items: list[dict]) -> None:
    _path().write_text(json.dumps(items, indent=1), encoding="utf-8", newline="\n")


# -- saved moments ----------------------------------------------------------------------------------------------------
MOMENT = "moments"


def moments(source: str | None = None, match: int | None = None) -> list[dict]:
    """Saved moments, oldest first: all, or one source's, or one match's."""
    out = [it for it in load(MOMENT) if source is None or it.get("source") == source]
    return [it for it in out if match is None or it.get("match") == int(match)]


def moment(mid: str) -> dict | None:
    return next((it for it in load(MOMENT) if it.get("id") == mid), None)


def add_moment(source: str, match: int, period: int, frame: int, opts: dict, selected: int | None, title: str,
               note: str = "", now: datetime | None = None) -> dict:
    """Save a moment as it is seen now: the frame, the player's whole options, the clicked player. Two saves of one
    frame are two moments (each its own note); the id hashes what was saved and when."""
    created = (now or datetime.now()).isoformat(timespec="seconds")
    ident = hashlib.sha1(f"{source}|{match}|{frame}|{created}".encode()).hexdigest()[:10]
    it = {"page": MOMENT, "id": ident, "source": source, "match": int(match), "period": int(period),
          "frame": int(frame), "opts": dict(opts), "selected": None if selected is None else int(selected),
          "note": note, "title": title, "created": created}
    _write(_all() + [it])
    return it


def update_moment(ident: str, **changes) -> None:
    _write([{**it, **changes} if it.get("page") == MOMENT and it.get("id") == ident else it for it in _all()])


def remove_moment(ident: str) -> None:
    _write([it for it in _all() if not (it.get("page") == MOMENT and it.get("id") == ident)])


CSV_COLUMNS = ["source", "match", "title", "clock", "frame", "note", "layers", "selected", "created", "id"]


def export_moments(source: str, clock_of, folder: Path | None = None) -> Path:
    """Write one source's saved moments to `moments/<source>.csv` beside `pitchside.toml` (Ben's notes and where they
    are; no tracking data). `clock_of(item)` gives the match clock. Returns the file written."""
    cfg = state.config_arg()
    base = folder or ((Path(cfg).resolve().parent if cfg else Path.cwd()) / "moments")
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{source}.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CSV_COLUMNS)
        for it in moments(source):
            w.writerow([it["source"], it["match"], it.get("title", ""), clock_of(it), it["frame"], it.get("note", ""),
                        " ".join(it.get("opts", {}).get("layers", [])), it.get("selected") or "", it.get("created", ""),
                        it["id"]])
    return path

