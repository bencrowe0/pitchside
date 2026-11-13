"""Column filters for any table, shared by the Table and Explore pages.

Pick columns to filter on; each gets the control that suits it: tick boxes for ids, booleans and categories with up
to 500 values (ids labelled with match, team or player names), a range slider for numbers (missing values kept unless
unticked), and "contains" text for everything else.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pitchside.core.db import quote
from pitchside.core.filters import Filter

from . import state
from .widgets import init, pick_many


def column_filters(name: str, view: str, types: dict, kinds: dict, prof_idx: pd.DataFrame, key: str,
                   expanded: bool = False) -> list[Filter]:
    out: list[Filter] = []
    n_on = len(st.session_state.get(f"{key}_cols_{name}_{view}__sel", []))
    # a fixed label keeps the expander open across reruns; it opens by itself once a column is picked
    with st.expander("Column filters", expanded=expanded or n_on > 0):
        fcols = pick_many("Filter on", list(types), key=f"{key}_cols_{name}_{view}",
                          format_func=lambda c: f"{c}  ·  {str(types[c]).lower()}")
        for c in fcols:
            k = kinds[c]
            distinct = prof_idx.at[c, "distinct_approx"] if c in prof_idx.index else None
            few = distinct is not None and distinct == distinct and distinct <= 500
            wkey = f"{key}_{name}_{view}_{c}"
            if k == "id" or k == "boolean" or (k == "category" and few):
                vals = state.query(name, f"SELECT DISTINCT {quote(c)} v FROM {quote(view)} WHERE {quote(c)} IS NOT NULL "
                                         f"ORDER BY 1 LIMIT 2000").v.tolist()
                names = state.labels(name, c)
                pick = pick_many(c, vals, key=wkey,
                                 format_func=lambda v, n=names: f"{n[v]}  ·  {v}" if v in n else str(v))
                if pick:
                    out.append(Filter(c, "in", pick, label=f"{c} ({len(pick)})"))
            elif k == "numeric":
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
