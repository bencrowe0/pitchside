"""Column filters for any table, shared by the Table and Explore pages.

Pick columns to filter on; each gets the control that suits it: tick boxes for ids, booleans and categories with up
to 500 values (ids labelled with match, team or player names), a range slider for numbers (missing values kept unless
unticked), and "contains" text for everything else.

The values offered for a column follow every other filter that's on (the sidebar's and the other columns'), so after
picking a match, the player list holds only that match's players. A value ticked earlier that no longer fits is
dropped.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pitchside.core.db import quote
from pitchside.core.filters import Filter, build_where

from . import state
from .widgets import init, pick_many


def _control(c: str, kinds: dict, prof_idx: pd.DataFrame) -> str:
    k = kinds[c]
    distinct = prof_idx.at[c, "distinct_approx"] if c in prof_idx.index else None
    few = distinct is not None and distinct == distinct and distinct <= 500
    if k == "id" or k == "boolean" or (k == "category" and few):
        return "pick"
    return "range" if k == "numeric" else "text"


def _from_state(c: str, control: str, wkey: str, prof_idx: pd.DataFrame) -> Filter | None:
    """The filter a column's controls currently hold (read from session state, before they're drawn)."""
    ss = st.session_state
    if control == "pick":
        pick = ss.get(f"{wkey}__sel") or []
        return Filter(c, "in", list(pick), label=f"{c} ({len(pick)})") if pick else None
    if control == "range":
        lo, hi = float(prof_idx.at[c, "min"]), float(prof_idx.at[c, "max"])
        rng, keep = tuple(ss.get(wkey, (lo, hi))), ss.get(f"{wkey}_null", True)
        if lo != hi and (rng != (lo, hi) or not keep):
            return Filter(c, "range", rng, keep_nulls=keep, label=f"{c} range")
        return None
    text = ss.get(wkey) or ""
    return Filter(c, "contains", text, label=f"{c} contains '{text}'") if text else None


def column_filters(name: str, view: str, types: dict, kinds: dict, prof_idx: pd.DataFrame, key: str,
                   side_filters: list[Filter] | None = None, expanded: bool = False) -> list[Filter]:
    side_filters = side_filters or []
    cols_key = f"{key}_cols_{name}_{view}"
    chosen_now = [c for c in st.session_state.get(f"{cols_key}__sel", []) if c in types]
    controls = {c: _control(c, kinds, prof_idx) for c in chosen_now}
    current = {c: _from_state(c, controls[c], f"{key}_{name}_{view}_{c}", prof_idx) for c in chosen_now}

    out: list[Filter] = []
    # a fixed label keeps the expander open across reruns; it opens by itself once a column is picked
    with st.expander("Column filters", expanded=expanded or bool(chosen_now)):
        fcols = pick_many("Filter on", list(types), key=cols_key,
                          format_func=lambda c: f"{c}  ·  {str(types[c]).lower()}")
        for c in fcols:
            control = controls.get(c) or _control(c, kinds, prof_idx)
            wkey = f"{key}_{name}_{view}_{c}"
            if control == "pick":
                others = side_filters + [f for o, f in current.items() if o != c and f is not None]
                w = build_where(others, set(types))
                cond = " AND ".join(w.clauses + [f"{quote(c)} IS NOT NULL"])
                vals = state.query(name, f"SELECT DISTINCT {quote(c)} v FROM {quote(view)} WHERE {cond} "
                                         f"ORDER BY 1 LIMIT 2000", w.params).v.tolist()
                names = state.labels(name, c)
                note = f"Values that fit the other filters ({len(vals):,})" if w.clauses else None
                pick = pick_many(c, vals, key=wkey, help=note,
                                 format_func=lambda v, n=names: f"{n[v]}  ·  {v}" if v in n else str(v))
                if pick:
                    out.append(Filter(c, "in", pick, label=f"{c} ({len(pick)})"))
            elif control == "range":
                lo, hi = float(prof_idx.at[c, "min"]), float(prof_idx.at[c, "max"])
                if lo == hi:
                    st.caption(f"{c}: a single value ({lo:g})")
                    continue
                a, b = st.columns([4, 1])
                init(wkey, (lo, hi))
                rng = a.slider(c, lo, hi, key=wkey)
                init(f"{wkey}_null", True)
                keep = b.checkbox("keep missing", key=f"{wkey}_null",
                                  help="Rows with no value aren't outside the range, they're unknown")
                if rng != (lo, hi) or not keep:
                    out.append(Filter(c, "range", rng, keep_nulls=keep, label=f"{c} range"))
            else:
                text = st.text_input(f"{c} contains", key=wkey)
                if text:
                    out.append(Filter(c, "contains", text, label=f"{c} contains '{text}'"))
    return out
