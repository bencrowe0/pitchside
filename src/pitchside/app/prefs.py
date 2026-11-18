"""Choices that survive closing the browser: the last source, filters and report settings come back next visit.

Streamlit forgets session state when the tab closes or reloads. Every run, the persisted widget values (the same keys
`widgets.keep_state` keeps across page switches) are written to `pitchside_state.json` beside `pitchside.toml`
(gitignored), and a new session starts from them (Ben, 16 Nov). Only plain values are kept (numbers, text, booleans and
lists of them); widgets reset any value that's no longer a valid option.
"""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from pitchside.app import state
from pitchside.app.widgets import NOT_SETTABLE, PERSIST_PREFIXES

LOADED, LAST = "prefs__loaded", "prefs__last"
# Not saved: one-off widget state, and Playback's marker types and layers, which open as the player's defaults every
# session (Ben, 18 Nov: "default to this setup on open": goals only, camera view only); they hold within a session.
# Nor the match report's section: it opens on Overview every session (Ben, 18 Nov), or on Playback for a URL frame.
SKIP = ("__ed_", "__find", "csv_", "dl_", "ch_", "nav__", "rp_pb_types_", "rp_pb_layers_", "rp_view_")


def _path() -> Path:
    cfg = state.config_arg()
    base = Path(cfg).resolve().parent if cfg else Path.cwd()
    return base / "pitchside_state.json"


def _plain(v) -> bool:
    if isinstance(v, (bool, int, float, str)) or v is None:
        return True
    return isinstance(v, (list, tuple)) and all(isinstance(x, (bool, int, float, str)) for x in v)


def wanted(key) -> bool:
    return (isinstance(key, str) and key.startswith(PERSIST_PREFIXES) and not key.endswith(NOT_SETTABLE)
            and not any(s in key for s in SKIP))


def snapshot(session) -> dict:
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in session.items() if wanted(k) and _plain(v)}


def restore() -> None:
    """First run of a session: put back the last saved choices (before any widget is drawn)."""
    if st.session_state.get(LOADED):
        return
    st.session_state[LOADED] = True
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for k, v in saved.items():
        if wanted(k) and k not in st.session_state:
            st.session_state[k] = v
    st.session_state[LAST] = saved


def save() -> None:
    """Write the current choices when they changed since the last write."""
    snap = snapshot(st.session_state)
    if snap == st.session_state.get(LAST):
        return
    try:
        _path().write_text(json.dumps(snap, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
        st.session_state[LAST] = snap
    except OSError:
        pass
