"""Reusable widgets.

`pick_many`: a dropdown of tick boxes (a button showing "Matches: 3 of 20" that opens a searchable list with a tick
per option, plus "Select all shown" / "Clear shown"). Used for every multiple choice in the app, so long lists
(340 event columns, 20 matches) stay compact and searchable.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence

import pandas as pd
import streamlit as st

TICK = "Show"

# Widget keys made by the app start with one of these. Streamlit forgets a widget's value when its page isn't shown;
# `keep_state` copies them into plain session state on every run, so switching pages and back restores everything.
PERSIST_PREFIXES = ("source", "f_", "table_view_", "tf", "tr_", "tg_", "ex", "ef", "sql_", "rp_", "pl_", "tm_")
NOT_SETTABLE = ("__all", "__none", "__clear")   # buttons can't be written to session state (keys of persisted widgets
# must not start with a persisted prefix if they are buttons; the Remove buttons use "btn_")


def keep_state() -> None:
    for k in list(st.session_state.keys()):
        if (isinstance(k, str) and k.startswith(PERSIST_PREFIXES) and "__ed_" not in k
                and not k.endswith(NOT_SETTABLE) and not k.startswith(("csv_", "dl_"))):
            st.session_state[k] = st.session_state[k]


def init(key: str, default, options=None):
    """Give a widget its default through session state (not the widget's own default argument), so a restored value
    and a default never clash. Resets when the stored value is no longer one of the options."""
    if key not in st.session_state or (options is not None and st.session_state[key] not in list(options)):
        st.session_state[key] = default
    return key


def _set(sel_key: str, ver_key: str, value: list) -> None:
    st.session_state[sel_key] = value
    st.session_state[ver_key] = st.session_state.get(ver_key, 0) + 1


def _apply(editor_key: str, sel_key: str, ver_key: str, shown: list, options: list, max_n: int | None) -> None:
    edits = st.session_state[editor_key].get("edited_rows", {})
    chosen = list(st.session_state[sel_key])
    for i, change in edits.items():
        if TICK not in change:
            continue
        opt = shown[int(i)]
        if change[TICK] and opt not in chosen:
            chosen.append(opt)
        elif not change[TICK] and opt in chosen:
            chosen.remove(opt)
    if max_n:
        chosen = chosen[-max_n:]  # keep the most recent picks
    order = {o: i for i, o in enumerate(options)}
    _set(sel_key, ver_key, sorted(chosen, key=lambda o: order.get(o, 1e9)) if not max_n else chosen)


def _add_found(find_key: str, sel_key: str, ver_key: str, options: list, max_n: int | None) -> None:
    value = st.session_state.get(find_key)
    if value is None:
        return
    chosen = [o for o in st.session_state[sel_key] if o != value] + [value]
    if max_n:
        chosen = chosen[-max_n:]
    else:
        order = {o: i for i, o in enumerate(options)}
        chosen.sort(key=lambda o: order.get(o, 1e9))
    st.session_state[find_key] = None
    _set(sel_key, ver_key, chosen)


def pick_many(label: str, options: Sequence, key: str, default: Sequence | None = None,
              format_func: Callable = str, empty_means_all: bool = False, max_n: int | None = None,
              help: str | None = None, width: str = "stretch") -> list:
    """Multiple choice as a dropdown of tick boxes. Returns the chosen options in option order (or pick order when
    `max_n` is set). The choice lives in st.session_state[f"{key}__sel"]."""
    options = list(options)
    sel_key, ver_key = f"{key}__sel", f"{key}__v"
    if sel_key not in st.session_state:
        st.session_state[sel_key] = [o for o in (default or []) if o in options]
    chosen = [o for o in st.session_state[sel_key] if o in options]
    if len(chosen) != len(st.session_state[sel_key]):  # values that no longer fit (other filters changed) are dropped
        st.session_state[sel_key] = chosen
    if empty_means_all and not chosen:
        summary = "all"
    elif len(chosen) <= 2 and chosen:
        summary = ", ".join(str(format_func(o)) for o in chosen)
    else:
        summary = f"{len(chosen)} of {len(options)}"
    with st.popover(f"{label}: {summary}", help=help, width=width):
        st.selectbox("Find", options, index=None, key=f"{key}__find", format_func=format_func,
                     placeholder="Type to find, Enter to tick", label_visibility="collapsed",
                     on_change=_add_found, args=(f"{key}__find", sel_key, ver_key, options, max_n))
        q = st.text_input("Narrow the list", key=f"{key}__q", placeholder="Narrow the list below (press Enter)",
                          label_visibility="collapsed")
        shown = [o for o in options if q.lower() in str(format_func(o)).lower()] if q else options
        if not max_n:
            c1, c2 = st.columns(2)
            c1.button("Select all shown", key=f"{key}__all", width="stretch",
                      on_click=_set, args=(sel_key, ver_key, [o for o in options if o in chosen or o in shown]))
            c2.button("Clear shown", key=f"{key}__none", width="stretch",
                      on_click=_set, args=(sel_key, ver_key, [o for o in chosen if o not in shown]))
        else:
            st.caption(f"Up to {max_n}; ticking another replaces the oldest.")
        df = pd.DataFrame({TICK: [o in chosen for o in shown], label: [str(format_func(o)) for o in shown]})
        editor_key = f"{key}__ed_{st.session_state.get(ver_key, 0)}_{abs(hash(q)) % 10**8}"
        st.data_editor(df, key=editor_key, hide_index=True, disabled=[label], width="stretch",
                       height=min(35 * len(df) + 38, 420),
                       column_config={TICK: st.column_config.CheckboxColumn(TICK, width="small")},
                       on_change=_apply, args=(editor_key, sel_key, ver_key, shown, options, max_n))
    return chosen


def clear_button(key: str, what: str = "comparison") -> None:
    """A small button that empties a pick_many choice (Ben, 16 Nov: turn a comparison off without searching)."""
    sel_key, ver_key = f"{key}__sel", f"{key}__v"
    st.button("", icon=":material/close:", key=f"{key}__clear", help=f"Clear the {what}", type="tertiary",
              disabled=not st.session_state.get(sel_key), on_click=_set, args=(sel_key, ver_key, []))
